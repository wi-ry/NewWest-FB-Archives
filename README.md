# New Westminster Facebook Archive

A searchable, combined archive of public Facebook posts from four New Westminster sources. The static site is published with GitHub Pages and uses Facebook's embed SDK for live post embeds.

**[Open the published archive](https://wi-ry.github.io/NewWest-FB-Archives/)**

## Sources

The archive currently includes:

- **New Westminster Progressives (NWP):** [Facebook page](https://www.facebook.com/nwprogress)
- **Mayor of New Westminster:** [Facebook profile](https://www.facebook.com/profile.php?id=61597455809774)
- **City of New Westminster:** [Facebook page](https://www.facebook.com/newwestminster)
- **Community First:** [Facebook page](https://www.facebook.com/CommunityFirstNW)

The sources are selected with the pills above the feed. Selected sources appear together in one chronological post feed rather than in separate page columns.

## Using the archive

- Search across the selected sources from the main search field.
- Open **Filters and Sort** to change sorting or grouping and apply year/month or date-range filters. Export matching results as CSV or JSON from the panel above Archive coverage in the statistics sidebar.
- Use the post links to open individual Facebook publications.
- The statistics sidebar shows archive coverage by source and monthly posting activity.
- Filter state is represented in the page URL, so a filtered view can be shared.
- Related-post links help navigate between matching archive entries when available.
- The layout uses a two-column desktop view: the post feed takes roughly two-thirds of the width and statistics occupy the right-hand column. On narrower screens the statistics move below the feed.

Date filters use recorded publication dates, not collection dates. Records without a publication date remain visible when no date filter is applied. Exact publication timestamps are stored as `publishedAt` when available; recent exact timestamps may be displayed relatively, while date-only records are shown as calendar dates.

Facebook embeds load as cards approach the viewport. This contacts Facebook, and Facebook controls the embedded content. The archive does not download and preserve the original Facebook media.

## Run locally

From the repository root, start a static HTTP server:

```powershell
py -m http.server 8000
```

Then open [http://localhost:8000](http://localhost:8000). Do not open `index.html` directly with a `file://` URL; browsers generally block the archive's JSONL fetches in that context.

## Archive data

The static viewer reads these JSON Lines files:

| File | Source |
| --- | --- |
| `collector/archive/profile-nwp.jsonl` | NWP |
| `collector/archive/profile-mayor.jsonl` | Mayor of New Westminster |
| `collector/archive/profile-newwestminster.jsonl` | City of New Westminster |
| `collector/archive/profile-communityfirstnw.jsonl` | Community First |

Records contain Facebook permalinks, descriptions, publication dates/timestamps when available, and captured comments when available. The collector captures up to eight top comments; this is not a complete comment thread. `addedAt` records when an item was added to the archive and is not used as its publication date.

## Collecting posts

The collector is in `collector/` and uses the [fbtool project](https://github.com/mharizanov/fbtool) to collect the four feeds and export them to the JSONL files above. It requires Node.js 22+, npm, Python 3.15+, Google Chrome, and a manually authenticated local Facebook browser profile.

See [collector/README.md](collector/README.md) for setup, login, collection, archive format, and optional publishing instructions. The browser profile and local database are excluded from Git; do not commit or share them. Facebook may expire sessions or require additional verification. The collector does not bypass login challenges, CAPTCHAs, access controls, or anti-automation measures.

## GitHub Pages deployment

The workflow in `.github/workflows/pages.yml` deploys the static site when changes are pushed to `main`, and it can also be run manually from GitHub Actions. It publishes `index.html`, `assets/`, and the four JSONL archives. Merge changes into `main` for the production Pages deployment.

## Limitations

- Facebook controls embedded content and may restrict, remove, or change it.
- Collection depends on Facebook's undocumented GraphQL payloads and may need maintenance when they change.
- Captured comments are partial and media remains hosted by Facebook; this is an archive index, not a full offline mirror.
- Collection requires a valid Facebook session and may stop when Facebook presents a checkpoint or changes access requirements.
- This independent archive is not affiliated with or endorsed by Meta, the City of New Westminster, the Mayor, NWP, or Community First.
