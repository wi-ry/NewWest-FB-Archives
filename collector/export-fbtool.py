import json
import sqlite3
import unicodedata
from pathlib import Path
from urllib.parse import parse_qs, urlencode, urlsplit

COLLECTOR_DIR = Path(__file__).resolve().parent
DB_PATH = COLLECTOR_DIR / "archive" / "fbtool.db"


PROFILE_ID = "61597455809774"
CITY_SLUG = "newwestminster"
COMMUNITY_SLUG = "CommunityFirstNW"

def is_nwp_post(url: str) -> bool:
    path = urlsplit(url).path.lower()
    return path.startswith("/nwprogress/posts/") or path.startswith("/reel/")


def is_city_post(url: str) -> bool:
    return urlsplit(url).path.lower().startswith("/newwestminster/posts/")


def is_community_post(url: str) -> bool:
    path = urlsplit(url).path.lower()
    return path.startswith("/communityfirstnw/posts/") or path.startswith("/reel/")


def is_mayor_post(url: str) -> bool:
    parts = urlsplit(url)
    path = parts.path.lower()
    if path.startswith(f"/{PROFILE_ID}/posts/"):
        return True
    if path != "/permalink.php":
        return False
    query = parse_qs(parts.query)
    return query.get("id") == [PROFILE_ID] and bool(query.get("story_fbid", [""])[0])


ARCHIVES = {
    "nwprogress": {
        "path": COLLECTOR_DIR / "archive" / "profile-nwp.jsonl",
        "accept": is_nwp_post,
    },
    "61597455809774": {
        "path": COLLECTOR_DIR / "archive" / "profile-mayor.jsonl",
        "accept": is_mayor_post,
    },
    CITY_SLUG: {
        "path": COLLECTOR_DIR / "archive" / "profile-newwestminster.jsonl",
        "accept": is_city_post,
    },
    COMMUNITY_SLUG: {
        "path": COLLECTOR_DIR / "archive" / "profile-communityfirstnw.jsonl",
        "accept": is_community_post,
    },
}


def canonical_url(raw_url: str | None) -> str | None:
    if not isinstance(raw_url, str) or not raw_url.strip():
        return None

    try:
        parts = urlsplit(raw_url)
        hostname = parts.hostname
    except ValueError:
        return None

    if hostname not in {"facebook.com", "www.facebook.com", "m.facebook.com"}:
        return None
    if parts.scheme not in {"http", "https"}:
        return None

    path = parts.path.rstrip("/")
    if not path:
        return None
    if path.lower() == "/permalink.php":
        query = parse_qs(parts.query)
        story_id = query.get("story_fbid", [""])[0]
        profile_id = query.get("id", [""])[0]
        if not story_id or not profile_id:
            return None
        permalink_query = urlencode({"story_fbid": story_id, "id": profile_id})
        return f"https://www.facebook.com/permalink.php?{permalink_query}"
    return f"https://www.facebook.com{path}"


def archive_for_post(group_slug: str, raw_url: str | None) -> dict | None:
    archive = ARCHIVES.get(group_slug)
    url = canonical_url(raw_url)
    if not archive or not url:
        return None
    return archive if archive["accept"](url) else None


def post_text(raw_text: str | None) -> str | None:
    if not raw_text:
        return None
    text = raw_text.split("\n[top comments]\n", 1)[0].strip()
    return text or None


def post_comments(raw_text: str | None) -> list[dict[str, str | None]]:
    marker = "\n[top comments]\n"
    if not raw_text or marker not in raw_text:
        return []

    comments: list[dict[str, str | None]] = []
    for line in raw_text.split(marker, 1)[1].splitlines():
        if line.startswith("  > "):
            entry = line[4:]
            author, separator, text = entry.partition(": ")
            comments.append({
                "author": author.strip() if separator and author.strip() else None,
                "text": text if separator else entry,
            })
        elif comments:
            comments[-1]["text"] = (comments[-1]["text"] or "") + "\n" + line

    return comments


def _is_empty(value: object) -> bool:
    return value is None or value == "" or value == [] or value == {}


def _comment_key(comment: object) -> tuple | None:
    if isinstance(comment, dict):
        author = comment.get("author")
        text = comment.get("text")
        if not isinstance(author, str):
            author = ""
        if not isinstance(text, str):
            return None
        normalized_text = " ".join(text.split())
        if not normalized_text:
            return None
        return ("comment", author.strip(), normalized_text)

    # Preserve unusual legacy comment values rather than silently discarding them.
    try:
        return ("legacy", json.dumps(comment, sort_keys=True, ensure_ascii=False))
    except (TypeError, ValueError):
        return ("legacy-repr", repr(comment))


def merge_comments(existing: object, incoming: object) -> list:
    """Union comment lists, preserving order and removing exact normalized duplicates."""
    merged = []
    seen = set()
    for collection in (existing, incoming):
        if not isinstance(collection, list):
            continue
        for comment in collection:
            key = _comment_key(comment)
            if key is None or key in seen:
                continue
            seen.add(key)
            merged.append(comment)
    return merged


def _timestamp_sort_value(value: object):
    if not isinstance(value, str) or not value.strip():
        return None
    from datetime import datetime, timezone

    try:
        parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _earliest_timestamp(existing: object, incoming: object):
    """Keep the chronologically earliest parseable timestamp; don't guess on invalid conflicts."""
    if _is_empty(existing):
        return incoming
    if _is_empty(incoming):
        return existing

    existing_parsed = _timestamp_sort_value(existing)
    incoming_parsed = _timestamp_sort_value(incoming)
    if existing_parsed is None or incoming_parsed is None:
        return existing
    return incoming if incoming_parsed < existing_parsed else existing


def merge_record(existing: dict, new_data: dict) -> dict:
    """Merge duplicate records without discarding existing fields or incoming missing metadata."""
    merged = existing.copy()

    for key, value in new_data.items():
        if key == "url":
            if _is_empty(merged.get(key)) and not _is_empty(value):
                merged[key] = value
        elif key == "comments":
            comments = merge_comments(merged.get(key), value)
            if comments or "comments" in merged or not _is_empty(value):
                merged[key] = comments
        elif key == "addedAt":
            merged[key] = _earliest_timestamp(merged.get(key), value)
        elif key == "description":
            current = merged.get(key)
            if _is_empty(current):
                if not _is_empty(value):
                    merged[key] = value
            elif isinstance(current, str) and isinstance(value, str):
                if len(value) > len(current):
                    merged[key] = value
        elif _is_empty(merged.get(key)):
            if not _is_empty(value):
                merged[key] = value

    return merged


def _content_dedupe_key(record: dict) -> tuple[str, str] | None:
    """Identify exact same-day copies within one source archive."""
    published_date = record.get("publishedDate")
    description = record.get("description")
    if not isinstance(published_date, str) or not published_date.strip():
        return None
    if not isinstance(description, str) or not description.strip():
        return None

    normalized_description = " ".join(
        unicodedata.normalize("NFKC", description).casefold().split()
    )
    if not normalized_description:
        return None
    return published_date.strip(), normalized_description


def deduplicate_records(records: dict[str, dict]) -> tuple[dict[str, dict], int]:
    """Merge same-day identical posts, retaining every alternate Facebook URL."""
    deduplicated: dict[str, dict] = {}
    content_urls: dict[tuple[str, str], str] = {}
    duplicates_merged = 0

    # Stable URL ordering makes the retained permalink deterministic across runs.
    for url, record in sorted(records.items()):
        key = _content_dedupe_key(record)
        if key is None or key not in content_urls:
            deduplicated[url] = record.copy()
            if key is not None:
                content_urls[key] = url
            continue

        canonical_url = content_urls[key]
        merged = merge_record(deduplicated[canonical_url], record)
        merged["url"] = canonical_url

        alternate_urls = set()
        for source in (deduplicated[canonical_url], record):
            existing_urls = source.get("duplicateUrls", [])
            if isinstance(existing_urls, list):
                alternate_urls.update(
                    item for item in existing_urls
                    if isinstance(item, str) and item
                )
        alternate_urls.add(url)
        alternate_urls.discard(canonical_url)
        if alternate_urls:
            merged["duplicateUrls"] = sorted(alternate_urls)

        merged["publishedAt"] = _earliest_timestamp(
            deduplicated[canonical_url].get("publishedAt"),
            record.get("publishedAt"),
        )
        deduplicated[canonical_url] = merged
        duplicates_merged += 1

    return deduplicated, duplicates_merged


def load_existing(archive_path: Path) -> dict[str, dict]:
    records: dict[str, dict] = {}
    if not archive_path.exists():
        return records

    for line_number, line in enumerate(
        archive_path.read_text(encoding="utf-8").splitlines(), 1
    ):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as error:
            raise RuntimeError(
                f"Invalid JSON on archive line {line_number}: {error}"
            ) from error
        if not isinstance(record, dict):
            raise RuntimeError(
                f"Invalid archive record on line {line_number}: expected a JSON object, "
                f"got {type(record).__name__}."
            )

        url = canonical_url(record.get("url"))
        if url:
            record["url"] = url
            records[url] = merge_record(records.get(url, {}), record)
    return records


def export_archives(
    db_path: Path = DB_PATH,
    archive_slugs: list[str] | None = None,
) -> dict[str, int]:
    if not db_path.exists():
        raise RuntimeError(
            f"fbtool database not found at {db_path}. Run the collector first."
        )

    selected_archives = {
        slug: config
        for slug, config in ARCHIVES.items()
        if archive_slugs is None or slug in archive_slugs
    }
    unknown_slugs = set(archive_slugs or ()) - ARCHIVES.keys()
    if unknown_slugs:
        raise ValueError(f"Unknown archive slug(s): {', '.join(sorted(unknown_slugs))}.")
    if not selected_archives:
        raise ValueError("At least one archive must be selected.")

    connection = sqlite3.connect(db_path)
    connection.row_factory = sqlite3.Row
    try:
        rows = connection.execute(
            f"""
            SELECT group_slug, permalink, text, posted_at, scraped_at
            FROM posts
            WHERE group_slug IN ({",".join("?" for _ in selected_archives)})
            ORDER BY group_slug, posted_at
            """,
            tuple(selected_archives),
        ).fetchall()
    finally:
        connection.close()

    archives = {
        slug: load_existing(config["path"])
        for slug, config in selected_archives.items()
    }

    # Older exports incorrectly classified City Page posts under the Mayor profile.
    # Move those records to the City archive when both archives are being maintained.
    if PROFILE_ID in archives and CITY_SLUG in archives:
        for url, record in list(archives[PROFILE_ID].items()):
            if is_city_post(url):
                archives[CITY_SLUG][url] = merge_record(
                    archives[CITY_SLUG].get(url, {}),
                    record,
                )
                del archives[PROFILE_ID][url]

    for row in rows:
        slug = row["group_slug"]
        url = canonical_url(row["permalink"])
        if slug == PROFILE_ID and is_city_post(url or "") and CITY_SLUG in selected_archives:
            slug = CITY_SLUG
        archive = archive_for_post(slug, url)
        if not archive:
            continue

        records = archives[slug]
        existing = records.get(url)
        posted_at = row["posted_at"]
        published_date = posted_at[:10] if posted_at else None
        description = post_text(row["text"])
        comments = post_comments(row["text"])

        if existing:
            records[url] = merge_record(existing, {
                "publishedDate": published_date,
                "publishedAt": posted_at,
                "description": description,
                "comments": comments,
                "addedAt": row["scraped_at"],
                "source": "fbtool",
            })
            continue

        record = {
            "url": url,
            "description": description,
            "publishedDate": published_date,
            "publishedAt": posted_at,
            "addedAt": row["scraped_at"] or "",
            "source": "fbtool",
        }
        if comments:
            record["comments"] = comments
        records[url] = record

    counts = {}
    for slug, records in archives.items():
        records, duplicates_merged = deduplicate_records(records)
        archive_path = selected_archives[slug]["path"]
        archive_path.parent.mkdir(parents=True, exist_ok=True)
        contents = "\n".join(
            json.dumps(record, ensure_ascii=False, sort_keys=False)
            for record in sorted(records.values(), key=lambda item: item["url"])
        )
        archive_path.write_text(
            contents + ("\n" if contents else ""),
            encoding="utf-8",
        )
        counts[slug] = len(records)
        print(
            f"Exported {len(records)} posts to {archive_path} "
            f"({duplicates_merged} duplicate-content records merged)"
        )
    return counts


def main() -> None:
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--archive",
        action="append",
        choices=ARCHIVES,
        help="export only this archive (may be specified more than once)",
    )
    args = parser.parse_args()
    export_archives(archive_slugs=args.archive)


if __name__ == "__main__":
    main()
