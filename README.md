# ETSF25 peer reviews

A single-page, self-contained reading edition of peer feedback for the ETSF25 project and essay drafts. Built as a static site with no dependencies or build step required to serve it.

**Live site:** <https://feedback.memagu.com/>

**Local preview:** run `python3 -m http.server 8080` and open <http://localhost:8080/>.

## What’s inside

| File | Purpose |
| --- | --- |
| `index.html` | The generated site — complete, self-contained, and ready to serve |
| `favicon.svg` | Site icon |
| `build_page.py` | Generator that turns the review files into `index.html` |
| `reviews/project/draft-1/report.pdf` | The reviewed project draft, shown beside the comments |
| `reviews/project/draft-1/aksel-sjögärd.txt` | Project review by Aksel Sjögärd |
| `reviews/project/draft-1/alexander-sörensen-ristinmaa.txt` | Project review by Alexander Sörensen Ristinmaa |
| `reviews/project/draft-1/johannes-persson.txt` | Project review by Johannes Persson |
| `reviews/project/draft-1/maxwell-kav.txt` | Project review by Maxwell Kav |
| `reviews/project/draft-1/valdemar-rasmusson.txt` | Project review by Valdemar Rasmusson |
| `reviews/project/draft-1/viktor-lindström.txt` | Project review by Viktor Lindström |
| `reviews/essays/android/draft-1/essay.pdf` | The reviewed Android essay |
| `reviews/essays/android/draft-1/annie-predel.txt` | Essay review by Annie Predel |
| `reviews/essays/android/draft-1/mattias-lorin.txt` | Essay review by Mattias Lorin |
| `AGENTS.md` | Repository context and conventions for coding agents |
| `.nojekyll` | Tells GitHub Pages to serve the files as-is |

## Navigation and behavior

- Top switch: **Project / Essays**
- Essays have an **essay picker** (`Android`) and a **draft picker** (`Draft 1`)
- Reviewer tabs sit below the active essay/draft or project draft
- Every view has a linkable hash, e.g. `#project/draft-1/johannes-persson` or `#essays/android/draft-1/annie-predel`
- **Read / Compare** toggles the PDF split view; mobile defaults to Read
- Click anywhere on a question card to mark it handled; reviews complete automatically when all questions are handled
- Completion is stored per question in the browser (`localStorage`) on that device

## Adding or editing reviews

Project drafts live under `reviews/project/<draft>/`. Essays live under `reviews/essays/<essay>/<draft>/`.

Each draft folder contains:

- one reviewed PDF (`report.pdf` or `essay.pdf` is preferred; otherwise the first PDF is used);
- one `.txt` file per reviewer.

The filename becomes the reviewer name (hyphens → spaces, title-cased), and the draft folder name becomes the draft label.

After editing or adding files:

```sh
python3 build_page.py
```

If two reviews in the same draft have identical question + answer bodies, the build prints a warning naming both files.

The script uses only the Python standard library. The generated `index.html` embeds all CSS and JavaScript, so it also works when opened directly from disk.

## Deployment

The site is published from the **`main`** branch (`/` root) with GitHub Pages at:

**https://feedback.memagu.com/**

The custom domain is configured through `CNAME` (`feedback.memagu.com`). After changing a review or the generator:

```sh
python3 build_page.py
git add -A
git commit -m "Update reviews"
git push origin main
```

GitHub Pages rebuilds automatically. No GitHub Actions workflow is required, and `index.html` is committed and ready to serve.

## Notes

- Each review opens with a short overall comment, separated from the numbered criteria by `---`. The generator renders that opening as the summary block.
- Essay questions can use `SECTION 1 …` headings and bullet lists in the prompt or answer; the generator preserves these through the parser and the reading view.
- All document text is presented unchanged. Only the layout, typography, navigation, and local completion tracking were added.
- Completing a review triggers a small confetti celebration; completing every review in the active draft triggers a larger one. Confetti is skipped when the browser requests reduced motion.
- Question handling and review completion are per browser and per device — there is no backend, account, or shared state.
