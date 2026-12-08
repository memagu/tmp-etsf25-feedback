# AGENTS.md

Context for coding agents working on this repository. Read this before changing the generator or the review content.

## What this is

A static reading and review-tracking site for **ETSF25 project and essay drafts**. It presents several reviewers' plain-text feedback beside the reviewed PDF, grouped by collection, document and draft.

- **Live site:** <https://feedback.memagu.com/>
- **Repository:** <https://github.com/memagu/tmp-etsf25-feedback>
- **Branch:** `main`
- **Deployment:** GitHub Pages, root of `main`, custom domain via `CNAME`

There is no backend, database, account system, package manager, or runtime dependency. Everything is a static GitHub Pages site.

## Stack

- **Generator:** `build_page.py` — Python 3 standard library only
- **Output:** `index.html` — fully self-contained (inline CSS and JS)
- **Content:** `reviews/project/<draft>/` and `reviews/essays/<essay>/<draft>/`
- **Hosting:** GitHub Pages with `.nojekyll` and `CNAME`

The site source of truth is `build_page.py` plus the review files. **Never hand-edit `index.html`**; it is regenerated and overwritten.

## Repository layout

```text
.
├── build_page.py
├── index.html                     # generated, committed
├── reviews/
│   ├── project/
│   │   └── draft-1/
│   │       ├── report.pdf
│   │       ├── aksel-sjögärd.txt
│   │       ├── alexander-sörensen-ristinmaa.txt
│   │       ├── johannes-persson.txt
│   │       ├── maxwell-kav.txt
│   │       ├── valdemar-rasmusson.txt
│   │       └── viktor-lindström.txt
│   └── essays/
│       └── android/
│           └── draft-1/
│               ├── essay.pdf
│               ├── annie-predel.txt
│               └── mattias-lorin.txt
├── favicon.svg
├── CNAME                          # feedback.memagu.com — do not remove/overwrite
├── .nojekyll
├── README.md                      # user-facing docs
└── AGENTS.md                      # this file
```

Filenames become reviewer display names (hyphens → spaces, title-cased). Directory names become project drafts or essay/draft labels. Keep existing filenames unless the user asks: slugs are used in URLs and browser storage.

## Build

```sh
python3 build_page.py
```

The generator discovers:

- `reviews/project/<draft>/` — project drafts;
- `reviews/essays/<essay>/<draft>/` — essay drafts.

For each draft it finds one PDF, preferring `report.pdf`, then `essay.pdf`, then the first PDF. Every `.txt` in the draft becomes a reviewer tab.

`index.html` is rewritten. If two reviews in the same draft have identical question + answer bodies (summary excluded), the build prints a warning naming both files.

Do not assume a fixed question count; project reviews currently use 15 criteria, while the essay reviews use 10. Missing answers render as “No answer written.” **Do not invent or copy an answer** — content is the reviewers' source material.

Smoke-test with:

```sh
python3 -m http.server 8080
# http://localhost:8080/
```

There is no separate lint or test suite.

## Review text format

A review file can contain, in order:

1. **Optional summary** — free text at the top, followed by a line containing only `---`. Rendered as the reviewer summary.
2. **Optional `INSTRUCTIONS:` block** — rendered as a callout. A trailing `Note:` line is kept separately.
3. **Sections** — all-caps headings such as `OVERALL`, `REFERENCES`, or essay-style headings such as `SECTION 1 - Introduction and Ecosystem - Full draft`.
4. **Numbered questions** — `1. …`, `2. …`, etc., followed by an answer.

Supported answer layouts:

- blank line after the question, then the answer;
- an `Answer:` prefix;
- an answer on the line immediately after a question ending in `?`;
- bullet lists in either the question prompt or the answer. Bullet lines are preserved and rendered as visual bullets.

The question parser stops at a line ending in `?`; a following bullet list is treated as part of the question prompt. Section headings starting with `SECTION <number>` are recognized even when mixed-case. Prefer explicit `Answer:` markers or blank lines when introducing a new format, then verify the parsed answer count.

## Parser and generator internals

- `discover_collections()` — builds the `project` collection and one section per essay directory.
- `discover_drafts()` — reads drafts, reviewers, display names, ASCII slugs, routes and group keys.
- `find_pdf()` — chooses `report.pdf`, `essay.pdf`, or the first PDF in a draft folder.
- `read_lines()`, `is_rule()`, `is_section()`, `parse()` — line-based parser.
- `append_line()` — preserves line breaks for bullets while joining wrapped prose.
- `rich_text()` — renders newline/bullet content for questions, answers and summaries.
- `review_body()` — duplicate detection, ignoring the summary.
- `render_doc()`, `render_toc()` — document and sidebar rendering.
- `main()` — renders navigation, all documents, the PDF pane and `index.html`.

Slugs are ASCII-normalized (`ö` → `o`) via `unicodedata`. Project review slugs preserve the original `draft-1-<reviewer>` format so existing browser completion state survives. Essay review slugs use `essays-<essay>-<draft>-<reviewer>`.

## Navigation and URLs

The site is one HTML page with client-side view switching:

- Collection switch: **Project / Essays**
- For essays: essay picker (`Android`) + draft picker (`Draft 1`)
- For projects: draft picker
- Reviewer tabs below the active draft
- Searchable hash routes:
  - `#project/draft-1/<reviewer-slug>`
  - `#essays/android/draft-1/<reviewer-slug>`

The old document-slug hashes (for example `#draft-1-johannes-persson`) are still accepted on load and rewritten to the new route. `hashchange` updates the view. The PDF pane and per-draft completion progress follow the selected draft.

## Site behavior

- **Read / Compare:** Compare (default on desktop) shows the PDF left and the active review right; Read restores the normal sidebar layout. Mobile defaults to Read and stacks Compare vertically.
- **Question cards are clickable:** clicking anywhere toggles handled; the hint reads “Click to complete” and changes to a green “Completed” pill. Handled cards get a green fill. Text selection is guarded.
- **Per-question state** is stored in `localStorage` under `etsf25-question-handled-v1`, keyed as `<doc-slug>|<question-number>`. The legacy `etsf25-feedback-complete-v1` key is ignored.
- A review becomes complete when all its questions are handled. The header shows `n / N handled` → `Complete`; the tab gets a ✓; the draft shows `x / N complete`.
- **Celebrations:** a review completion triggers a small confetti rain; completing every review in the active draft triggers a larger one. Card/hint/status animations and short haptics accompany completion. All motion/confetti is skipped for `prefers-reduced-motion: reduce`.
- **Search:** `/` focuses, `Esc` clears; only the active review is filtered.
- **Print / PDF:** prints the active review; PDF and navigation controls are hidden.
- **PDF pane:** native browser PDF viewer; blank/black iframes in headless screenshots are usually a headless limitation. Use the “Open PDF” link to verify.

## Design conventions

- Editorial, warm paper theme: paper `#f2ecdf`, ink `#201c16`, rust `#a63f27`, gold `#c2954f`, completion green `#3e6b50`.
- Fonts are local stacks (IBM Plex Serif/Sans/Mono with fallbacks). Do not add external font/CDN dependencies.
- The shell scales up to ~1880px. Split view uses most of the viewport; keep it responsive from FHD to UHD.
- Keep the site self-contained and offline-capable apart from the PDF. No frameworks, bundlers, analytics, or network calls.
- Preserve the editorial look and interaction language (“Read / Compare”, “Handled”, “Completed”).
- The context row uses underlined **Project / Essays** tabs and compact essay/draft pills. On narrow screens, context labels are hidden but the collection switch and pickers must remain usable.

## Deployment workflow

GitHub Pages is configured for **`main` / root** and `feedback.memagu.com`.

```sh
python3 build_page.py
git add -A
git commit -m "…"
git push origin main
```

Pages rebuilds automatically. Optional status check:

```sh
gh api repos/memagu/tmp-etsf25-feedback/pages/builds/latest --jq .status
```

Do not rewrite history or force-push on `main`; do not remove or overwrite `CNAME`.

## Current caveats (as of 8 Dec 2026)

- Maxwell Kav's Q15 in the project draft is missing; it correctly renders “No answer written.”
- The project and essay reviews are distinct; duplicate detection produced no warnings on the latest build.
- Review files are UTF-8, often with BOM/CRLF; preserve characters and source language (some feedback is Swedish).
- Browser completion state is local to each browser/device. There is no shared completion state.
- The generated `index.html` must be rebuilt and committed together with content or generator changes.
