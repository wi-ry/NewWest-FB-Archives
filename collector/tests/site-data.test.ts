import assert from "node:assert/strict";
import { access } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import { resolve } from "node:path";
import { test } from "node:test";

import { loadArchive } from "../src/archive.js";

const archiveDirectory = fileURLToPath(new URL("../archive/", import.meta.url));

test("the published NWP archive contains Facebook records", async () => {
  const posts = await loadArchive(resolve(archiveDirectory, "profile-nwp.jsonl"));

  assert.ok(posts.size > 0, "expected the NWP seed archive to contain posts");

  for (const post of posts.values()) {
    assert.match(new URL(post.url).hostname, /(^|\\.)facebook\\.com$/i);
  }
});

test("the Mayor profile archive is a separate valid JSONL archive", async () => {
  const filePath = resolve(archiveDirectory, "profile-mayor.jsonl");
  await access(filePath);
  const posts = await loadArchive(filePath);
  const secondPost = posts.get(
    "https://www.facebook.com/permalink.php?story_fbid=pfbid0282hAKiKBJkMg34zTGZR6ytaYRJpxE1X8DJb9jaqzhC3x6zbpzowbfyiG9cob1kZzl&id=61597455809774"
  );

  for (const post of posts.values()) {
    assert.match(new URL(post.url).hostname, /(^|\\.)facebook\\.com$/i);
  }

  assert.equal(secondPost?.publishedDate, "2026-12-11");
  assert.equal(secondPost?.publishedAt, "2026-12-11T08:33:00-07:00");
});
