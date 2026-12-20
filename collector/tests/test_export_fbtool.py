import importlib.util
import json
import sqlite3
import tempfile
import unittest
from pathlib import Path


EXPORTER_PATH = Path(__file__).resolve().parents[1] / "export-fbtool.py"
SPEC = importlib.util.spec_from_file_location("export_fbtool", EXPORTER_PATH)
export_fbtool = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(export_fbtool)


class ExportFbtoolTests(unittest.TestCase):
    def test_exporter_targets_all_four_published_archive_files(self):
        expected = {
            "nwprogress": "profile-nwp.jsonl",
            "61597455809774": "profile-mayor.jsonl",
            "newwestminster": "profile-newwestminster.jsonl",
            "CommunityFirstNW": "profile-communityfirstnw.jsonl",
        }
        self.assertEqual(
            {slug: config["path"].name for slug, config in export_fbtool.ARCHIVES.items()},
            expected,
        )

    def test_deduplicates_same_day_identical_posts_and_preserves_metadata(self):
        records = {
            "https://www.facebook.com/nwprogress/posts/first": {
                "url": "https://www.facebook.com/nwprogress/posts/first",
                "description": "A property tax update\n\nMore details.",
                "publishedDate": "2026-12-04",
                "publishedAt": "2026-12-04T07:20:43",
                "addedAt": "2026-12-11T21:06:09Z",
                "comments": [{"author": "A", "text": "First comment"}],
            },
            "https://www.facebook.com/nwprogress/posts/second": {
                "url": "https://www.facebook.com/nwprogress/posts/second",
                "description": "  A PROPERTY TAX UPDATE More details.  ",
                "publishedDate": "2026-12-04",
                "publishedAt": "2026-12-04T07:20:40",
                "addedAt": "2026-12-16T01:52:06Z",
                "comments": [{"author": "B", "text": "Second comment"}],
            },
            "https://www.facebook.com/nwprogress/posts/other-day": {
                "url": "https://www.facebook.com/nwprogress/posts/other-day",
                "description": "A property tax update More details.",
                "publishedDate": "2026-12-05",
            },
            "https://www.facebook.com/nwprogress/posts/other-text": {
                "url": "https://www.facebook.com/nwprogress/posts/other-text",
                "description": "A different update.",
                "publishedDate": "2026-12-04",
            },
            "https://www.facebook.com/nwprogress/posts/no-date": {
                "url": "https://www.facebook.com/nwprogress/posts/no-date",
                "description": "A property tax update More details.",
            },
        }

        deduplicated, merged_count = export_fbtool.deduplicate_records(records)

        self.assertEqual(merged_count, 1)
        self.assertEqual(len(deduplicated), 4)
        canonical_url = "https://www.facebook.com/nwprogress/posts/first"
        merged = deduplicated[canonical_url]
        self.assertEqual(
            merged["duplicateUrls"],
            ["https://www.facebook.com/nwprogress/posts/second"],
        )
        self.assertEqual(
            merged["publishedAt"],
            "2026-12-04T07:20:40",
        )
        self.assertEqual(
            [comment["author"] for comment in merged["comments"]],
            ["A", "B"],
        )

        rerun, rerun_merged_count = export_fbtool.deduplicate_records(deduplicated)
        self.assertEqual(rerun_merged_count, 0)
        self.assertEqual(rerun, deduplicated)

    def test_deduplicates_only_within_each_source_archive(self):
        same_post = {
            "url": "https://www.facebook.com/newwestminster/posts/city-copy",
            "description": "Identical public notice",
            "publishedDate": "2026-12-04",
        }
        city_records, city_count = export_fbtool.deduplicate_records({
            same_post["url"]: same_post,
            "https://www.facebook.com/newwestminster/posts/city-copy-2": {
                **same_post,
                "url": "https://www.facebook.com/newwestminster/posts/city-copy-2",
            },
        })
        nwp_records, nwp_count = export_fbtool.deduplicate_records({
            "https://www.facebook.com/nwprogress/posts/nwp-copy": {
                **same_post,
                "url": "https://www.facebook.com/nwprogress/posts/nwp-copy",
            },
        })

        self.assertEqual(city_count, 1)
        self.assertEqual(len(city_records), 1)
        self.assertEqual(nwp_count, 0)
        self.assertEqual(len(nwp_records), 1)

    def test_exports_each_page_to_its_own_archive(self):
        with tempfile.TemporaryDirectory() as temporary_directory:
            directory = Path(temporary_directory)
            database_path = directory / "fbtool.db"
            nwp_path = directory / "posts.jsonl"
            profile_path = directory / "profile.jsonl"
            city_path = directory / "city.jsonl"
            original_archives = export_fbtool.ARCHIVES
            export_fbtool.ARCHIVES = {
                "nwprogress": {
                    "path": nwp_path,
                    "accept": export_fbtool.is_nwp_post,
                },
                "61597455809774": {
                    "path": profile_path,
                    "accept": export_fbtool.is_mayor_post,
                },
                "newwestminster": {
                    "path": city_path,
                    "accept": export_fbtool.is_city_post,
                },
            }
            self.addCleanup(setattr, export_fbtool, "ARCHIVES", original_archives)

            existing_profile_post = {
                "url": "https://www.facebook.com/61597455809774/posts/old",
                "description": "Maintainer-entered post",
                "publishedDate": None,
                "addedAt": "2026-01-01T00:00:00.000Z",
                "source": "manual",
            }
            existing_city_post = {
                "url": "https://www.facebook.com/newwestminster/posts/legacy-city",
                "description": "Previously misclassified City post",
                "publishedDate": "2026-11-30",
                "addedAt": "2026-12-01T00:00:00.000Z",
                "source": "fbtool",
            }
            profile_path.write_text(
                "\n".join(json.dumps(record) for record in [existing_profile_post, existing_city_post]) + "\n",
                encoding="utf-8",
            )

            connection = sqlite3.connect(database_path)
            try:
                connection.execute(
                    """
                    CREATE TABLE posts (
                        group_slug TEXT,
                        permalink TEXT,
                        text TEXT,
                        posted_at TEXT,
                        scraped_at TEXT
                    )
                    """
                )
                connection.executemany(
                    "INSERT INTO posts VALUES (?, ?, ?, ?, ?)",
                    [
                        (
                            "nwprogress",
                            "https://www.facebook.com/nwprogress/posts/new",
                            "NWP post",
                            "2026-12-01T12:00:00",
                            "2026-12-02T00:00:00Z",
                        ),
                        (
                            "61597455809774",
                            "https://www.facebook.com/61597455809774/posts/new",
                            "Mayor of New Westminster post",
                            "2026-12-03T12:00:00",
                            "2026-12-04T00:00:00Z",
                        ),
                        (
                            "61597455809774",
                            "https://www.facebook.com/newwestminster/posts/new",
                            "City of New Westminster post",
                            "2026-12-08T12:00:00",
                            "2026-12-09T00:00:00Z",
                        ),
                        (
                            "newwestminster",
                            "https://www.facebook.com/newwestminster/posts/current-slug",
                            "City post collected under its own source slug",
                            "2026-12-09T12:00:00",
                            "2026-12-10T00:00:00Z",
                        ),
                        (
                            "61597455809774",
                            "https://www.facebook.com/anotherpage/posts/wrong",
                            "Wrong page",
                            "2026-12-05T12:00:00",
                            "2026-12-06T00:00:00Z",
                        ),
                        (
                            "61597455809774",
                            "https://www.facebook.com/permalink.php?story_fbid=pfbid0282hAKiKBJkMg34zTGZR6ytaYRJpxE1X8DJb9jaqzhC3x6zbpzowbfyiG9cob1kZzl&id=61597455809774",
                            "Another Mayor of New Westminster post",
                            "2026-12-06T12:00:00",
                            "2026-12-07T00:00:00Z",
                        ),
                    ],
                )
                connection.commit()
            finally:
                connection.close()

            counts = export_fbtool.export_archives(database_path)

            self.assertEqual(counts, {"nwprogress": 1, "61597455809774": 3, "newwestminster": 3})
            nwp_records = [
                json.loads(line) for line in nwp_path.read_text().splitlines()
            ]
            profile_records = [
                json.loads(line) for line in profile_path.read_text().splitlines()
            ]
            self.assertEqual([record["description"] for record in nwp_records], ["NWP post"])
            self.assertEqual(
                {record["description"] for record in profile_records},
                {
                    "Mayor of New Westminster post",
                    "Another Mayor of New Westminster post",
                    "Maintainer-entered post",
                },
            )

            city_records = [json.loads(line) for line in city_path.read_text().splitlines()]
            self.assertEqual(
                {record["description"] for record in city_records},
                {"City of New Westminster post", "Previously misclassified City post", "City post collected under its own source slug"},
            )

            nwp_before = nwp_path.read_bytes()
            city_before = city_path.read_bytes()
            counts = export_fbtool.export_archives(
                database_path, archive_slugs=["61597455809774"]
            )
            self.assertEqual(counts, {"61597455809774": 3})
            self.assertEqual(nwp_path.read_bytes(), nwp_before)
            self.assertEqual(city_path.read_bytes(), city_before)


if __name__ == "__main__":
    unittest.main()
