# NWP Facebook collector and archive data

A local collector using the [fbtool](https://github.com/mharizanov/fbtool) submodule. fbtool captures Facebook GraphQL feed payloads; the exporter writes the NWP Page, Mayor of New Westminster profile, City of New Westminster Page, and Community First Page posts, descriptions, comments, and exact publication timestamps to separate JSONL archives.

Automated collection from Facebook may require prior written permission under Meta's terms. Playwright does not change those requirements. This prototype does not bypass login, CAPTCHA, access controls, or anti-automation measures.

## Requirements

- Node.js 22 or newer
- npm
- Python 3.11 or newer
- Google Chrome
- Git (only needed for submodule setup or `--publish`)

## Setup

From this directory:

```powershell
npm install
git submodule update --init --recursive
python -m venv .venv
.venv/Scripts/python -m pip install -r fbtool/requirements.txt
npm run check
npm test
```

## Update the archive

From Git Bash or another Bash shell, run:

```bash
bash update.sh
```

The script runs the TypeScript and Python checks, then collects the NWP Page, the Mayor of New Westminster profile at `profile.php?id=61597455809774`, the City of New Westminster Page at `https://www.facebook.com/newwestminster`, and the Community First Page at `https://www.facebook.com/CommunityFirstNW` into separate JSONL archives. It ensures the Mayor, City, and Community First feeds are present in an existing local fbtool configuration without changing its other settings. On the first run, add `--login` to open Facebook for manual sign-in:

```bash
bash update.sh --login
```

To commit and push the updated post archive from a non-default branch, add `--publish`:

```bash
bash update.sh --publish
```

Publishing is refused on `main` and `master`. The workflow deploys the site from `main`; merge the archive changes there for the normal Pages deployment.

Activate the virtual environment before running collector commands, or replace `python` in the scripts with the virtual-environment interpreter. The collector uses Google Chrome and an existing persistent browser profile under `browser-profile/`, which is excluded from Git. Do not copy or share this profile.

Before the first collection, log in manually:

```powershell
npm run collect -- --login
```

The login window closes after Facebook sets the saved session cookie. Then scrape and export the Page feed:

```powershell
npm run collect
```

This runs fbtool incrementally, stores its SQLite data locally in `archive/fbtool.db`, then exports the NWP, Mayor, City, and Community First records to the four published JSONL files in `archive/` (`profile-nwp.jsonl`, `profile-mayor.jsonl`, `profile-newwestminster.jsonl`, and `profile-communityfirstnw.jsonl`). It fills exact `publishedAt` timestamps when available. `npm start` runs the same collection command. Facebook's undocumented GraphQL payload structure can change, so collection can fail when Facebook changes its format.


## Publishing to GitHub

The collector saves records locally by default. To commit and push the archive, run:

```powershell
npm run collect -- --publish
```

Publishing is intentionally refused on `main` or `master`. Use a testing branch and configure Git authentication before enabling this option.

## Archive format

Each line in `archive/posts.jsonl` is one record:

```json
{
  "url": "https://www.facebook.com/nwprogress/posts/example",
  "description": "Optional description",
  "publishedDate": "2026-12-12",
  "publishedAt": "2026-12-12T08:30:00",
  "comments": [
    { "author": "Optional author", "text": "Captured comment text" }
  ],
  "addedAt": "2026-12-12T00:00:00.000Z",
  "source": "fbtool"
}
```

The URL is the record's primary permalink. `publishedDate` is the calendar date; `publishedAt` is the exact local timestamp when fbtool provides one. The viewer shows relative time for exact timestamps less than 24 hours old. `comments` contains up to eight captured top comments and is omitted when none are available. Existing records are preserved, and fbtool fills missing descriptions, dates, and captured comments. `source` is `manual` for maintainer-entered records and `fbtool` for records discovered by the collector.

Every export run also deduplicates records within each source archive when the publication date and complete post text match after Unicode, case, and whitespace normalization. It keeps one deterministic primary permalink, stores the other permalinks in `duplicateUrls`, and merges captured comments and available timestamps. Records from different sources are not merged. This step is idempotent and runs automatically after each scheduled or manually triggered collection workflow.

## Resolve Facebook embeds

The oEmbed resolver is an optional legacy utility and is not used by the site or the update script. To run it explicitly:

```powershell
npm run resolve
```

To commit and push the post archive and the resulting `oembed.jsonl` from your current non-default branch:

```powershell
npm run resolve -- --publish
```

The resolver calls Meta's Graph API oEmbed endpoints without an access token, using the canonical permalink already in the archive. Post permalinks use `oembed_post`; `/reel/` permalinks use `oembed_video`.

Results are stored separately in `archive/oembed.jsonl`; the original `posts.jsonl` records are never modified. Successful resolutions are cached and skipped on later runs. Failed requests are retained with their error message and retried on the next run. The site does not read or publish this file; it renders cards with Facebook's SDK. API availability varies by URL format and Meta's access rules, so a failed resolution does not mean the original permalink is invalid.

The resolver uses sequential requests and does not attempt to bypass login, access controls, or Meta restrictions. Embed HTML is untrusted third-party content: the website must render it using Facebook's supported embed mechanism, not inject arbitrary HTML without appropriate controls.

## Static archive viewer

The repository-root `index.html` is a combined archive viewer. It loads the four JSONL files listed in the root README and presents posts from selected sources in one chronological feed. Source selection and the primary search remain visible; the **Filters and Sort** accordion contains sorting, grouping, and date filters. CSV/JSON export is available in the statistics sidebar above Archive coverage.

The desktop layout places the post feed in the left two-thirds and archive statistics in a right-hand sidebar. The sidebar contains archive coverage by source and monthly posting activity. On narrower screens, the statistics move below the feed. The viewer also supports shareable filtered URLs, individual post links, and related-post navigation where matching records are available.

Run the site from the repository root using a local HTTP server (for example, `py -m http.server 8000`) and open `http://localhost:8000`. Do not use a `file://` URL; the browser needs HTTP to fetch the JSONL files. Facebook embeds load lazily through Facebook's supported SDK. The viewer does not inject arbitrary API-returned HTML.

## Current limitations

- Collection is incremental and may require Facebook login or manual checkpoint resolution.
- fbtool depends on Facebook's undocumented GraphQL payload structure, which can change.
- The exporter includes up to eight top comments when fbtool captured them; this is not a complete comment thread. Media remains live Facebook content and is not downloaded.
- The legacy oEmbed resolver is optional and does not affect the site.
- Scheduling is not built in.
