import assert from "node:assert/strict";
import { mkdtemp, readFile, rm, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { test } from "node:test";

import {
  loadArchive,
  normalizeFacebookUrl,
  saveArchive,
  validatePublishedDate
} from "../src/archive.js";
import type { ArchivePost } from "../src/types.js";

test("normalizes a Facebook permalink and removes tracking parameters", () => {
  assert.equal(
    normalizeFacebookUrl("https://m.facebook.com/nwprogress/posts/123/?ref=share#top"),
    "https://www.facebook.com/nwprogress/posts/123"
  );
});

test("preserves the required identifiers in legacy Facebook post permalinks", () => {
  const storyFbid = "pfbid0282hAKiKBJkMg34zTGZR6ytaYRJpxE1X8DJb9jaqzhC3x6zbpzowbfyiG9cob1kZzl";
  assert.equal(
    normalizeFacebookUrl(
      `https://www.facebook.com/permalink.php?story_fbid=${storyFbid}&id=61597455809774&ref=share#top`
    ),
    `https://www.facebook.com/permalink.php?story_fbid=${storyFbid}&id=61597455809774`
  );
  assert.throws(() =>
    normalizeFacebookUrl("https://www.facebook.com/permalink.php?id=61597455809774")
  );
});

test("rejects non-Facebook URLs and the Page homepage", () => {
  assert.throws(() => normalizeFacebookUrl("https://example.com/post"));
  assert.throws(() => normalizeFacebookUrl("https://www.facebook.com/"));
  assert.throws(() => normalizeFacebookUrl("https://www.facebook.com/nwprogress"));
  assert.throws(() => normalizeFacebookUrl("https://www.facebook.com/nwprogress/"));
});

test("validates optional publication dates", () => {
  assert.equal(validatePublishedDate("2026-12-12"), "2026-12-12");
  assert.equal(validatePublishedDate(""), null);
  assert.throws(() => validatePublishedDate("2026-02-30"));
  assert.throws(() => validatePublishedDate("12/12/2026"));
});

test("saves and reloads archive records without duplicates", async () => {
  const directory = await mkdtemp(join(tmpdir(), "nwp-collector-"));
  const filePath = join(directory, "posts.jsonl");

  const post: ArchivePost = {
    url: "https://www.facebook.com/nwprogress/posts/123",
    description: "Example post",
    publishedDate: "2026-12-12",
    publishedAt: "2026-12-12T08:30:00",
    comments: [{ author: "Example commenter", text: "Example comment" }],
    addedAt: "2026-12-12T00:00:00.000Z",
    source: "manual"
  };

  try {
    await saveArchive(filePath, new Map([[post.url, post]]));

    const raw = await readFile(filePath, "utf8");
    assert.equal(raw.trim().split("\n").length, 1);

    const loaded = await loadArchive(filePath);
    assert.deepEqual(loaded.get(post.url), post);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});
test("loads archive records without a description as null", async () => {
  const directory = await mkdtemp(join(tmpdir(), "nwp-collector-"));
  const filePath = join(directory, "posts.jsonl");
  const url = "https://www.facebook.com/nwprogress/posts/456";

  try {
    await writeFile(
      filePath,
      `${JSON.stringify({
        url,
        publishedDate: "2026-12-16",
        addedAt: "2026-12-17T00:00:00.000Z",
        source: "fbtool"
      })}\\n`,
      "utf8"
    );

    const loaded = await loadArchive(filePath);
    assert.equal(loaded.get(url)?.description, null);
  } finally {
    await rm(directory, { recursive: true, force: true });
  }
});

