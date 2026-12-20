import { mkdir, readFile, writeFile } from "node:fs/promises";
import { dirname } from "node:path";
import type { ArchiveComment, ArchivePost } from "./types.js";

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function parseComments(value: unknown, lineNumber: number): ArchiveComment[] | undefined {
  if (value === undefined) return undefined;
  if (!Array.isArray(value)) {
    throw new Error(`Archive line ${lineNumber} has invalid comments.`);
  }

  return value.map((comment) => {
    if (
      !isRecord(comment) ||
      !(comment.author === null || typeof comment.author === "string") ||
      typeof comment.text !== "string"
    ) {
      throw new Error(`Archive line ${lineNumber} has an invalid comment.`);
    }

    return { author: comment.author, text: comment.text };
  });
}

function parseArchivePost(value: unknown, lineNumber: number): ArchivePost {
  if (!isRecord(value)) {
    throw new Error(`Archive line ${lineNumber} must contain a JSON object.`);
  }

  const { url, description, publishedDate, publishedAt, addedAt, source } = value;
  const comments = parseComments(value.comments, lineNumber);

  if (
    typeof url !== "string" ||
    !(description === undefined || description === null || typeof description === "string") ||
    !(publishedDate === null || typeof publishedDate === "string") ||
    (publishedAt !== undefined && !(publishedAt === null || typeof publishedAt === "string")) ||
    typeof addedAt !== "string" ||
    (source !== "manual" && source !== "fbtool")
  ) {
    throw new Error(`Archive line ${lineNumber} has an invalid record shape.`);
  }

  return {
    url,
    description: description ?? null,
    publishedDate,
    ...(publishedAt === undefined ? {} : { publishedAt }),
    ...(comments === undefined ? {} : { comments }),
    addedAt,
    source
  };
}

export async function loadArchive(
  filePath: string
): Promise<Map<string, ArchivePost>> {
  const posts = new Map<string, ArchivePost>();

  let contents: string;

  try {
    contents = await readFile(filePath, "utf8");
  } catch (error) {
    if (isRecord(error) && error.code === "ENOENT") {
      return posts;
    }

    throw error;
  }

  const lines = contents.split(/\r?\n/);

  for (const [index, line] of lines.entries()) {
    if (!line.trim()) continue;

    let parsed: unknown;

    try {
      parsed = JSON.parse(line);
    } catch {
      throw new Error(`Invalid JSON on archive line ${index + 1}.`);
    }

    const post = parseArchivePost(parsed, index + 1);
    posts.set(post.url, post);
  }

  return posts;
}

export async function saveArchive(
  filePath: string,
  posts: Map<string, ArchivePost>
): Promise<void> {
  await mkdir(dirname(filePath), { recursive: true });

  const contents = [...posts.values()]
    .sort((left, right) => left.url.localeCompare(right.url))
    .map((post) => JSON.stringify(post))
    .join("\n");

  await writeFile(filePath, contents ? `${contents}\n` : "", "utf8");
}

export function normalizeFacebookUrl(rawUrl: string): string {
  let url: URL;

  try {
    url = new URL(rawUrl.trim());
  } catch {
    throw new Error("Please enter a valid URL.");
  }

  const allowedHosts = new Set([
    "facebook.com",
    "www.facebook.com",
    "m.facebook.com"
  ]);

  if (
    !["http:", "https:"].includes(url.protocol) ||
    !allowedHosts.has(url.hostname.toLowerCase())
  ) {
    throw new Error("URL must be an HTTP(S) Facebook URL.");
  }

  const normalizedPath = url.pathname.replace(/\/+$/, "") || "/";
  const pagePath = "/nwprogress";

  if (normalizedPath === "/" || normalizedPath.toLowerCase() === pagePath) {
    throw new Error("Please enter a post permalink, not the Page homepage.");
  }

  if (normalizedPath.toLowerCase() === "/permalink.php") {
    const storyFbid = url.searchParams.get("story_fbid");
    const profileId = url.searchParams.get("id");
    if (!storyFbid || !profileId) {
      throw new Error("Please enter a valid Facebook post permalink.");
    }

    const query = new URLSearchParams({ story_fbid: storyFbid, id: profileId });
    return `https://www.facebook.com/permalink.php?${query.toString()}`;
  }

  // Drop tracking query parameters and fragments from path-based permalinks.
  return `https://www.facebook.com${normalizedPath}`;
}

export function validatePublishedDate(value: string): string | null {
  const trimmed = value.trim();

  if (!trimmed) return null;

  if (!/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    throw new Error("Date must use YYYY-MM-DD format.");
  }

  const parsed = new Date(`${trimmed}T00:00:00.000Z`);

  if (Number.isNaN(parsed.getTime()) || parsed.toISOString().slice(0, 10) !== trimmed) {
    throw new Error("Please enter a real calendar date.");
  }

  return trimmed;
}
