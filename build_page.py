#!/usr/bin/env python3
"""Turn the peer-review .txt files into one readable HTML page."""

import html
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import quote

ROOT = Path(__file__).resolve().parent
REVIEWS = ROOT / "reviews"

DRAFT_NAME = "ETSF25 project draft"


SECTION_RE = re.compile(r"^[A-Z][A-Z0-9 &/,\.\-]{2,48}$")
ESSAY_SECTION_RE = re.compile(r"^SECTION\s+\d+\b", re.I)
Q_RE = re.compile(r"^(\d+)\.\s*(.*)$", re.S)
QUOTE_RE = re.compile(r"“[^”]{1,260}”")


def read_lines(path: Path):
    text = path.read_text(encoding="utf-8-sig")
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    return [line.rstrip() for line in text.split("\n")]


def is_rule(line: str) -> bool:
    stripped = line.strip()
    return len(stripped) >= 3 and (set(stripped) == {"-"} or set(stripped) == {"*"} or set(stripped) == {"_"})


def is_section(line: str) -> bool:
    stripped = line.strip()
    if ESSAY_SECTION_RE.match(stripped) and len(stripped) <= 100:
        return True
    return (
        len(stripped) <= 50
        and bool(SECTION_RE.match(stripped))
        and stripped.upper() == stripped
        and not Q_RE.match(stripped)
    )


def append_line(text: str, line: str) -> str:
    return text + ("\n" if line.lstrip().startswith(("-", "•")) else " ") + line


def parse(path: Path):
    lines = read_lines(path)
    sections = []
    current = None
    current_q = None
    i = 0

    def new_section(title, kind="section"):
        nonlocal current, current_q
        current = {
            "title": title.capitalize() if title.isupper() else title,
            "kind": kind,
            "questions": [],
        }
        if kind == "instructions":
            current["bullets"] = []
        sections.append(current)
        current_q = None

    while i < len(lines):
        line = lines[i].strip()

        if not line:
            i += 1
            continue

        if is_rule(line):
            i += 1
            continue

        # "INSTRUCTIONS:" callout
        if line.rstrip(":").strip().upper() == "INSTRUCTIONS":
            new_section("Instructions", "instructions")
            i += 1
            while i < len(lines):
                candidate = lines[i].strip()
                if not candidate:
                    i += 1
                    continue
                if is_section(candidate) or Q_RE.match(candidate):
                    break
                if candidate.lower().startswith("note:"):
                    current.setdefault("notes", []).append(candidate)
                elif candidate.startswith(("-", "•")):
                    current["bullets"].append(candidate.lstrip("-• ").strip())
                elif current["bullets"]:
                    current["bullets"][-1] += " " + candidate
                i += 1
            continue

        if is_section(line):
            new_section(line.rstrip(":").strip())
            i += 1
            continue

        if current is None:
            new_section("Summary", "intro")
            current["paragraphs"] = []

        match = Q_RE.match(line)
        if match:
            number = int(match.group(1))
            question = match.group(2).strip()
            i += 1

            # Wrapped question lines (files without blank lines between Q and A).
            # Once a line ends the question, the next block is the answer.
            if not question.endswith("?"):
                while i < len(lines):
                    candidate = lines[i].strip()
                    if not candidate:
                        break
                    if candidate.lower().startswith("answer:"):
                        break
                    if is_section(candidate) or Q_RE.match(candidate):
                        break
                    question = append_line(question, candidate)
                    i += 1
                    if candidate.endswith("?"):
                        break

            # Essay questions may be followed immediately by a bullet list
            # describing the criteria. That list belongs to the question.
            if question.endswith("?") and i < len(lines) and lines[i].strip().startswith(("-", "•")):
                while i < len(lines):
                    candidate = lines[i].strip()
                    if not candidate or not candidate.startswith(("-", "•")):
                        break
                    question += "\n" + candidate
                    i += 1

            current_q = {"number": number, "question": question, "answers": []}
            current["questions"].append(current_q)

            # Optional blank line before the answer
            while i < len(lines) and not lines[i].strip():
                i += 1

            marker = Q_RE.match(lines[i].strip()) if i < len(lines) else None
            if (
                i < len(lines)
                and not is_section(lines[i])
                and not marker
            ):
                answer_line = lines[i].strip()
                if answer_line.lower().startswith("answer:"):
                    answer_line = answer_line[len("Answer:") :].strip()
                answer = answer_line
                i += 1
                while i < len(lines):
                    candidate = lines[i].strip()
                    if not candidate:
                        break
                    if is_section(candidate) or Q_RE.match(candidate):
                        break
                    if candidate.lower().startswith("answer:"):
                        break
                    answer = append_line(answer, candidate)
                    i += 1
                if answer:
                    current_q["answers"].append(answer)
            continue

        # Stray paragraph after a question: treat it as another answer block
        if current_q is not None:
            paragraph = line
            i += 1
            while i < len(lines):
                candidate = lines[i].strip()
                if not candidate or is_section(candidate) or Q_RE.match(candidate):
                    break
                paragraph = append_line(paragraph, candidate)
                i += 1
            current_q["answers"].append(paragraph)
            continue

        if current.get("kind") == "intro":
            paragraph = line
            i += 1
            while i < len(lines):
                candidate = lines[i].strip()
                if (
                    not candidate
                    or is_rule(candidate)
                    or is_section(candidate)
                    or Q_RE.match(candidate)
                ):
                    break
                paragraph = append_line(paragraph, candidate)
                i += 1
            current["paragraphs"].append(paragraph)
            continue

        i += 1

    return sections


def inline(text: str) -> str:
    escaped = html.escape(text)
    escaped = QUOTE_RE.sub(lambda m: f'<span class="quote">{m.group(0)}</span>', escaped)
    return escaped


def rich_text(text: str) -> str:
    parts = []
    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            continue
        bullet = stripped.startswith(("-", "•"))
        if bullet:
            stripped = stripped.lstrip("-• ").strip()
        rendered = inline(stripped)
        if bullet:
            rendered = f'<span class="bullet">•</span>{rendered}'
        parts.append(rendered)
    return "<br>".join(parts)


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.lower())
    text = text.encode("ascii", "ignore").decode("ascii")
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def display_name(stem: str) -> str:
    words = re.split(r"[-_\s]+", stem)
    return " ".join(word[:1].upper() + word[1:] for word in words if word)


def natural_key(text: str):
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", text)]


def find_pdf(directory: Path):
    for name in ("report.pdf", "essay.pdf"):
        candidate = directory / name
        if candidate.exists():
            return candidate
    pdfs = sorted(directory.glob("*.pdf"), key=lambda path: path.name.casefold())
    return pdfs[0] if pdfs else None


def discover_drafts(base_dir, collection, section, section_title, route_prefix, group_prefix):
    drafts = []
    if not base_dir.exists():
        return drafts

    for draft_dir in sorted((p for p in base_dir.iterdir() if p.is_dir()), key=lambda p: natural_key(p.name)):
        paths = sorted(draft_dir.glob("*.txt"), key=lambda path: path.name.casefold())
        if not paths:
            continue

        pdf = find_pdf(draft_dir)
        pdf_url = quote(pdf.relative_to(ROOT).as_posix()) if pdf else ""
        pdf_name = pdf.name if pdf else ""
        draft_slug = slugify(draft_dir.name)
        draft_title = display_name(draft_dir.name)
        group = f"{group_prefix}-{draft_slug}"
        docs = []

        for path in paths:
            reviewer_slug = slugify(path.stem)
            name = display_name(path.stem)
            doc_slug = f"{draft_slug}-{reviewer_slug}" if collection == "project" else f"{group}-{reviewer_slug}"
            context_title = draft_title if collection == "project" else f"{section_title} · {draft_title}"
            docs.append(
                {
                    "file": path.name,
                    "path": path,
                    "relative": str(path.relative_to(ROOT)),
                    "slug": doc_slug,
                    "tab": name,
                    "short": name.split()[0] if name else path.stem,
                    "title": f"Peer review by {name}",
                    "note": f"Review of the {section_title} essay." if collection == "essays" else f"Review of the {DRAFT_NAME}.",
                    "collection": collection,
                    "section": section,
                    "section_title": section_title,
                    "draft": draft_slug,
                    "draft_title": draft_title,
                    "group": group,
                    "route": "/".join(route_prefix + [draft_slug, reviewer_slug]),
                    "context_title": context_title,
                    "pdf": pdf_url,
                    "pdf_name": pdf_name,
                }
            )

        drafts.append(
            {
                "slug": draft_slug,
                "title": draft_title,
                "group": group,
                "docs": docs,
                "pdf": pdf_url,
                "pdf_name": pdf_name,
            }
        )

    return drafts


def discover_collections():
    collections = []

    project_drafts = discover_drafts(
        REVIEWS / "project", "project", "etsf25", "ETSF25 project", ["project"], "project"
    )
    if project_drafts:
        collections.append(
            {
                "slug": "project",
                "title": "Project",
                "kind": "project",
                "sections": [{"slug": "etsf25", "title": "ETSF25 project", "drafts": project_drafts}],
            }
        )

    essay_sections = []
    essays_root = REVIEWS / "essays"
    if essays_root.exists():
        for essay_dir in sorted((p for p in essays_root.iterdir() if p.is_dir()), key=lambda p: natural_key(p.name)):
            section_slug = slugify(essay_dir.name)
            section_title = display_name(essay_dir.name)
            drafts = discover_drafts(
                essay_dir,
                "essays",
                section_slug,
                section_title,
                ["essays", section_slug],
                f"essays-{section_slug}",
            )
            if drafts:
                essay_sections.append({"slug": section_slug, "title": section_title, "drafts": drafts})

    if essay_sections:
        collections.append(
            {
                "slug": "essays",
                "title": "Essays",
                "kind": "essays",
                "sections": essay_sections,
            }
        )

    return collections


def render_doc(doc, sections, index):
    slug = doc["slug"]
    questions = [q for s in sections for q in s["questions"]]
    words = sum(len(q["question"].split()) + sum(len(a.split()) for a in q["answers"]) for q in questions)
    words += sum(len(p.split()) for s in sections if s["kind"] == "intro" for p in s["paragraphs"])

    out = []
    out.append(
        f'<section class="doc" id="doc-{slug}" data-doc="{slug}" '
        f'data-collection="{doc["collection"]}" data-section="{doc["section"]}" data-group="{doc["group"]}" '
        f'data-route="{html.escape(doc["route"], quote=True)}" data-context-title="{html.escape(doc["context_title"], quote=True)}" '
        f'data-pdf="{html.escape(doc["pdf"], quote=True)}" data-pdf-name="{html.escape(doc["pdf_name"], quote=True)}" '
        f'role="tabpanel" aria-labelledby="tab-{slug}" hidden>'
    )
    out.append('<div class="doc-head">')
    out.append('<div class="doc-head-top">')
    out.append('<div>')
    out.append(f'<p class="doc-kicker">{html.escape(doc["context_title"])} · Document {index:02d}</p>')
    out.append(f"<h2>{html.escape(doc['title'])}</h2>")
    out.append("</div>")
    out.append(
        f'<div class="review-status" aria-live="polite" aria-label="0 of {len(questions)} questions handled">'
        '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="9"/><path d="m8.5 12 2.5 2.5 4.5-5"/></svg>'
        f'<span class="review-status-label">0 / {len(questions)} handled</span>'
        "</div>"
    )
    out.append("</div>")
    out.append('<div class="doc-meta">')
    out.append(f"<code>{html.escape(doc['file'])}</code><span>{len(questions)} questions</span><span>~{words:,} words</span>")
    out.append("</div>")
    out.append(f'<p class="doc-note">{doc["note"]}</p>')
    out.append("</div>")

    for section in sections:
        if section["kind"] == "intro":
            out.append('<div class="doc-summary">')
            out.append('<p class="summary-label">Reviewer’s summary</p>')
            for paragraph in section["paragraphs"]:
                out.append(f'<p class="summary-text">{rich_text(paragraph)}</p>')
            out.append("</div>")
            continue

        sec_slug = f"{slug}-{slugify(section['title'])}"
        out.append(f'<section class="section" id="{sec_slug}" data-title="{html.escape(section["title"])}">')

        if section["kind"] == "instructions":
            out.append('<div class="callout">')
            out.append('<p class="callout-label">Instructions for the reviewer</p>')
            out.append("<ul>")
            for bullet in section["bullets"]:
                out.append(f"<li>{inline(bullet)}</li>")
            out.append("</ul>")
            for note in section.get("notes", []):
                out.append(f'<p class="callout-note">{inline(note)}</p>')
            out.append("</div>")
            out.append("</section>")
            continue

        numbers = [q["number"] for q in section["questions"]]
        range_label = f"Q{min(numbers)}–{max(numbers)}" if numbers else ""
        out.append('<div class="section-head">')
        out.append(f"<h2>{html.escape(section['title'])}</h2>")
        out.append(f'<span class="section-range">{range_label}</span>')
        out.append("</div>")

        for q in section["questions"]:
            qid = f"{slug}-q{q['number']}"
            search_blob = " ".join([q["question"]] + q["answers"]).lower()
            out.append(f'<article class="qa" id="{qid}" data-q="{q["number"]}" data-search="{html.escape(search_blob, quote=True)}">')
            out.append('<div class="qa-q">')
            out.append(f'<span class="num">{q["number"]:02d}</span>')
            out.append(f"<h3>{rich_text(q['question'])}</h3>")
            out.append(
                '<button class="qa-hint" type="button" aria-pressed="false" '
                f'aria-label="Mark question {q["number"]} as handled">Click to complete</button>'
            )
            out.append("</div>")
            if q["answers"]:
                out.append('<div class="qa-a">')
                for paragraph in q["answers"]:
                    out.append(f"<p>{rich_text(paragraph)}</p>")
                out.append("</div>")
            else:
                out.append('<div class="qa-a empty"><p>No answer written.</p></div>')
            out.append("</article>")

        out.append("</section>")

    out.append("</section>")
    return "\n".join(out), questions, words


def render_toc(doc, sections):
    slug = doc["slug"]
    out = [f'<nav class="toc-list" data-doc="{slug}" aria-label="Sections of {html.escape(doc["title"])}" hidden>']
    for section in sections:
        if section["kind"] != "section" or not section["questions"]:
            continue
        numbers = [q["number"] for q in section["questions"]]
        out.append(
            f'<a class="toc-link" href="#{slug}-{slugify(section["title"])}" data-section="{slug}-{slugify(section["title"])}">'
            f'<span class="toc-name">{html.escape(section["title"])}</span>'
            f'<span class="toc-range">{min(numbers)}–{max(numbers)}</span></a>'
        )
    out.append("</nav>")
    return "\n".join(out)


CSS = r"""
:root{
  --paper:#f2ecdf;
  --paper-2:#ece4d4;
  --card:#fffdf8;
  --ink:#201c16;
  --ink-soft:#3d372d;
  --muted:#776d5e;
  --line:#ddd2bf;
  --line-strong:#cbbca5;
  --accent:#a63f27;
  --accent-deep:#83301d;
  --accent-wash:#f3e4da;
  --gold:#c2954f;
  --green:#3e6b50;
  --green-wash:#e8efe6;
  --serif:"IBM Plex Serif", "Charter", "Iowan Old Style", Georgia, "Liberation Serif", serif;
  --sans:"IBM Plex Sans", ui-sans-serif, system-ui, -apple-system, "Segoe UI", Helvetica, Arial, sans-serif;
  --mono:"IBM Plex Mono", ui-monospace, "SFMono-Regular", Menlo, Consolas, monospace;
  --shadow:0 1px 2px rgba(72,48,24,.05), 0 14px 34px -22px rgba(72,48,24,.32);
}

*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{
  margin:0;
  color:var(--ink);
  background:
    radial-gradient(900px 420px at 8% -8%, rgba(194,149,79,.16), transparent 70%),
    radial-gradient(760px 460px at 100% 0%, rgba(166,63,39,.09), transparent 70%),
    var(--paper);
  font-family:var(--serif);
  font-size:17px;
  line-height:1.6;
  -webkit-font-smoothing:antialiased;
  text-rendering:optimizeLegibility;
}
body::before{
  content:"";
  position:fixed;
  inset:0;
  pointer-events:none;
  opacity:.35;
  background-image:url("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' width='180' height='180'%3E%3Cfilter id='n'%3E%3CfeTurbulence type='fractalNoise' baseFrequency='.9' numOctaves='3' stitchTiles='stitch'/%3E%3C/filter%3E%3Crect width='100%25' height='100%25' filter='url(%23n)' opacity='.055'/%3E%3C/svg%3E");
  z-index:0;
}
::selection{background:rgba(166,63,39,.18)}
a{color:var(--accent-deep)}
kbd{font-family:var(--mono);font-size:.82em;background:rgba(32,28,22,.06);padding:.14em .42em;border-radius:4px}
code{font-family:var(--mono);font-size:.82em;background:rgba(32,28,22,.06);padding:.14em .42em;border-radius:4px}
.wrap{width:min(1880px, calc(100% - clamp(32px, 4vw, 72px)));margin-inline:auto;position:relative;z-index:1}
.progress{position:fixed;top:0;left:0;height:2px;width:0;background:linear-gradient(90deg,var(--gold),var(--accent));z-index:60;transition:width .1s linear}

/* Masthead */
.masthead{padding:clamp(52px,7vw,86px) 0 34px}
.kicker{
  margin:0 0 18px;font-family:var(--mono);font-size:12px;font-weight:500;
  letter-spacing:.14em;text-transform:uppercase;color:var(--accent);
  display:flex;align-items:center;gap:10px;
}
.kicker .dot{width:6px;height:6px;border-radius:50%;background:var(--accent);box-shadow:0 0 0 4px rgba(166,63,39,.12)}
h1{
  margin:0;font-size:clamp(2.5rem,5.6vw,4.1rem);line-height:1.02;
  font-weight:600;letter-spacing:-.035em;max-width:15ch;
}
h1 em{font-style:italic;font-weight:400;color:var(--accent)}
.lede{margin:22px 0 0;max-width:56ch;font-size:1.08rem;color:var(--ink-soft);line-height:1.55}
.chips{display:flex;flex-wrap:wrap;gap:8px;margin-top:26px}
.chip{
  font-family:var(--mono);font-size:11px;letter-spacing:.05em;color:var(--muted);
  border:1px solid var(--line-strong);border-radius:999px;padding:5px 11px;
  background:rgba(255,253,248,.45);
}
.chip.accent{color:var(--accent-deep);border-color:rgba(166,63,39,.3);background:var(--accent-wash)}

/* Tabs */
.tabbar{
  position:sticky;top:0;z-index:40;
  background:rgba(242,236,223,.88);
  -webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);
  border-top:1px solid var(--line);
  border-bottom:1px solid var(--line-strong);
}
.tabbar-inner{display:flex;align-items:stretch;justify-content:space-between;gap:18px;border-top:1px solid var(--line)}
.context-row{display:flex;align-items:center;gap:12px;padding:9px 0 8px;flex-wrap:wrap}
.collection-switch{display:flex;align-items:center;gap:14px;flex:0 0 auto}
.collection-tab{
  appearance:none;background:none;border:0;border-bottom:2px solid transparent;
  padding:2px 0 3px;margin:0;font-family:var(--sans);font-size:13px;font-weight:600;
  color:var(--muted);cursor:pointer;transition:.16s ease;
}
.collection-tab:hover{color:var(--ink)}
.collection-tab[aria-pressed="true"]{color:var(--ink);border-bottom-color:var(--accent)}
.context-divider{width:1px;height:20px;background:var(--line-strong);flex:0 0 auto}
.context-group{display:flex;align-items:center;gap:7px;flex-wrap:wrap}
.context-group[hidden]{display:none}
.context-label{font-family:var(--mono);font-size:8.5px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);flex:0 0 auto}
.section-options,.draft-options-wrap{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
.draft-options{display:flex;align-items:center;gap:5px;flex-wrap:wrap}
.draft-options[hidden]{display:none}
.context-option{
  appearance:none;border:1px solid var(--line-strong);background:none;border-radius:999px;
  font-family:var(--sans);font-size:11px;font-weight:500;color:var(--muted);
  padding:3px 9px;cursor:pointer;white-space:nowrap;transition:.16s ease;
}
.context-option:hover{color:var(--ink);border-color:var(--muted)}
.context-option[aria-pressed="true"]{background:var(--ink);border-color:var(--ink);color:var(--paper)}
.round-actions{margin-left:auto;display:flex;align-items:center;gap:14px;flex:0 0 auto}
.round-progress{font-family:var(--mono);font-size:9.5px;letter-spacing:.04em;color:var(--muted);white-space:nowrap}
.round-progress.all-done{color:var(--green)}
.view-switch{
  display:flex;align-items:center;flex:0 0 auto;
  border:1px solid var(--line-strong);border-radius:999px;overflow:hidden;
  background:rgba(255,253,248,.5);
}
.view-switch button{
  appearance:none;border:0;background:none;cursor:pointer;
  font-family:var(--mono);font-size:9px;letter-spacing:.09em;text-transform:uppercase;
  color:var(--muted);padding:5px 10px;transition:.16s ease;
}
.view-switch button:hover{color:var(--ink)}
.view-switch button[aria-pressed="true"]{background:var(--ink);color:var(--paper)}
.tabs{display:flex;gap:6px;overflow-x:auto;scrollbar-width:none;flex:1 1 auto}
.tabs::-webkit-scrollbar{display:none}
.doc-tab{
  appearance:none;background:none;border:0;border-bottom:2px solid transparent;
  color:var(--muted);font-family:var(--sans);font-size:13.5px;font-weight:500;
  padding:12px 14px 11px;cursor:pointer;white-space:nowrap;
  display:flex;align-items:center;gap:9px;transition:color .18s ease,border-color .18s ease;
  margin-bottom:-1px;
}
.doc-tab:hover{color:var(--ink)}
.doc-tab[aria-selected="true"]{color:var(--ink);border-bottom-color:var(--accent)}
.doc-tab .tab-num{font-family:var(--mono);font-size:10.5px;color:var(--accent);letter-spacing:.04em}
.doc-tab[aria-selected="false"] .tab-num{color:var(--muted)}
.tab-label .mini{display:none}
.doc-tab .tab-count{
  font-family:var(--mono);font-size:10px;color:var(--muted);
  background:rgba(32,28,22,.055);border-radius:999px;padding:2px 7px;
}
.print-btn{
  align-self:center;display:inline-flex;align-items:center;gap:7px;
  font-family:var(--sans);font-size:12px;font-weight:500;color:var(--muted);
  background:none;border:1px solid var(--line-strong);border-radius:999px;
  padding:7px 13px;cursor:pointer;transition:.18s ease;flex:0 0 auto;
}
.print-btn:hover{color:var(--ink);border-color:var(--muted);background:rgba(255,253,248,.6)}
.print-btn svg{width:13px;height:13px}

/* Layout */
.layout{display:grid;grid-template-columns:236px minmax(0,820px);justify-content:center;gap:clamp(32px,5vw,64px);padding:46px 0 80px;align-items:start}
main{max-width:820px;width:100%}
.sidebar{position:sticky;top:94px;display:flex;flex-direction:column;gap:26px}

/* Split view with the reviewed draft */
.pdf-pane{display:none}
body.split-view .layout{grid-template-columns:minmax(0,1.45fr) minmax(0,1fr);justify-content:stretch;gap:28px}
body.split-view .sidebar{display:none}
body.split-view main{max-width:none}
body.split-view .pdf-pane{
  display:flex;flex-direction:column;position:sticky;top:94px;
  height:calc(100vh - 112px);min-height:520px;
  border:1px solid var(--line);border-radius:12px;overflow:hidden;
  background:var(--card);box-shadow:var(--shadow);
}
.pdf-head{
  display:flex;align-items:center;justify-content:space-between;gap:12px;
  padding:10px 14px;border-bottom:1px solid var(--line);
  background:linear-gradient(180deg,rgba(255,253,248,.95),rgba(255,253,248,.55));
}
.pdf-kicker{margin:0 0 2px;font-family:var(--mono);font-size:8.5px;letter-spacing:.1em;text-transform:uppercase;color:var(--muted)}
.pdf-name{margin:0;font-family:var(--sans);font-size:12px;font-weight:500;color:var(--ink);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.pdf-open{
  display:inline-flex;align-items:center;gap:5px;flex:0 0 auto;
  font-family:var(--sans);font-size:10.5px;font-weight:500;color:var(--accent-deep);
  text-decoration:none;white-space:nowrap;padding:5px 8px;border-radius:999px;
  border:1px solid rgba(166,63,39,.28);transition:.16s ease;
}
.pdf-open:hover{background:var(--accent-wash)}
.pdf-open svg{width:11px;height:11px}
.pdf-frame{flex:1;min-height:0;background:#e6dfd2}
.pdf-frame iframe{display:block;width:100%;height:100%;border:0}
.search{
  display:flex;align-items:center;gap:9px;background:var(--card);
  border:1px solid var(--line-strong);border-radius:9px;padding:9px 11px;
  box-shadow:0 1px 0 rgba(255,255,255,.7) inset;
  transition:border-color .18s ease,box-shadow .18s ease;
}
.search:focus-within{border-color:var(--accent);box-shadow:0 0 0 3px rgba(166,63,39,.1)}
.search svg{width:14px;height:14px;color:var(--muted);flex:0 0 auto}
.search input{
  appearance:none;border:0;background:none;outline:0;width:100%;
  font-family:var(--sans);font-size:13px;color:var(--ink);
}
.search input::placeholder{color:var(--muted)}
.search kbd{
  font-family:var(--mono);font-size:10px;color:var(--muted);
  border:1px solid var(--line);border-bottom-width:2px;border-radius:4px;padding:1px 5px;
}
.result-count{margin:-14px 0 0;font-family:var(--mono);font-size:10.5px;line-height:1.5;color:var(--accent-deep)}
.toc{display:flex;flex-direction:column;gap:16px}
.toc-label{margin:0 0 2px;font-family:var(--mono);font-size:10px;letter-spacing:.14em;text-transform:uppercase;color:var(--muted)}
.toc-list{display:flex;flex-direction:column;gap:2px}
.toc-link{
  display:flex;justify-content:space-between;align-items:baseline;gap:10px;
  text-decoration:none;color:var(--muted);font-family:var(--sans);font-size:13px;
  padding:7px 0 7px 13px;border-left:2px solid var(--line);
  transition:color .16s ease,border-color .16s ease,background .16s ease;
}
.toc-link:hover{color:var(--ink);border-left-color:var(--line-strong)}
.toc-link.active{color:var(--accent-deep);border-left-color:var(--accent);font-weight:500}
.toc-range{font-family:var(--mono);font-size:9.5px;color:var(--muted);opacity:.8}
.side-note{margin:0;padding-top:18px;border-top:1px solid var(--line);font-family:var(--sans);font-size:11.5px;line-height:1.6;color:var(--muted)}

/* Document */
.doc{animation:docIn .32s ease both}
@keyframes docIn{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}
.doc-head{padding-bottom:34px;border-bottom:1px solid var(--line-strong);margin-bottom:36px}
.doc-head-top{display:flex;align-items:flex-start;justify-content:space-between;gap:22px}
.doc-kicker{margin:0 0 10px;font-family:var(--mono);font-size:10.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent)}
.doc-head h2{margin:0;font-size:clamp(1.7rem,3vw,2.3rem);line-height:1.15;letter-spacing:-.02em;font-weight:600;max-width:24ch}
.review-status{
  display:inline-flex;align-items:center;gap:7px;flex:0 0 auto;
  font-family:var(--sans);font-size:11px;font-weight:500;color:var(--muted);
  background:rgba(255,253,248,.5);border:1px solid var(--line-strong);border-radius:999px;
  padding:6px 11px;white-space:nowrap;margin-top:2px;transition:.18s ease;
}
.review-status svg{width:14px;height:14px;opacity:.75}
.doc.is-complete .review-status{color:var(--green);border-color:rgba(62,107,80,.38);background:var(--green-wash)}
.doc.is-complete .review-status svg{opacity:1}
.doc.is-complete .doc-kicker{color:var(--green)}
.doc-tab.is-complete .tab-label::after{content:"✓";margin-left:6px;font-size:10px;font-weight:600;color:var(--green)}
.doc-meta{display:flex;flex-wrap:wrap;gap:4px 6px;margin-top:16px;font-family:var(--mono);font-size:10.5px;color:var(--muted)}
.doc-meta > * + *::before{content:"·";margin-right:10px;color:var(--line-strong)}
.doc-note{margin:14px 0 0;font-family:var(--sans);font-size:12px;color:var(--muted)}
.doc-note code{font-size:.92em}

.section{margin-bottom:44px;scroll-margin-top:104px}
.section-head{display:flex;align-items:baseline;justify-content:space-between;gap:16px;margin:0 0 18px;padding-bottom:9px;border-bottom:1px solid var(--line)}
.section-head h2{margin:0;font-family:var(--sans);font-size:11px;font-weight:600;letter-spacing:.17em;text-transform:uppercase;color:var(--ink-soft)}
.section-range{font-family:var(--mono);font-size:10px;color:var(--muted);letter-spacing:.04em}
.section:first-of-type{margin-top:0}

.qa{
  position:relative;background:var(--card);border:1px solid var(--line);border-radius:12px;
  padding:21px 23px 22px;margin-bottom:12px;box-shadow:var(--shadow);
  cursor:pointer;transition:border-color .2s ease,transform .2s ease,box-shadow .2s ease,background .28s ease;
}
.qa:hover{border-color:var(--line-strong);transform:translateY(-1px);box-shadow:0 1px 2px rgba(72,48,24,.05),0 20px 40px -26px rgba(72,48,24,.4)}
.qa-q{display:flex;gap:13px;align-items:flex-start}
.num{
  flex:0 0 auto;width:27px;height:27px;margin-top:2px;border:1px solid rgba(166,63,39,.5);border-radius:50%;
  display:inline-flex;align-items:center;justify-content:center;
  font-family:var(--mono);font-size:9.5px;font-weight:500;color:var(--accent);letter-spacing:.02em;
}
.qa h3{flex:1;min-width:0;margin:0;font-size:1.06rem;line-height:1.42;font-weight:600;letter-spacing:-.005em;color:var(--ink)}
.qa-hint{
  appearance:none;background:none;border:0;padding:2px 0;margin:1px 0 0 0;
  font-family:var(--sans);font-size:10.5px;font-weight:500;color:var(--muted);
  opacity:.72;cursor:pointer;white-space:nowrap;flex:0 0 auto;align-self:flex-start;
  transition:.16s ease;
}
.qa:hover .qa-hint{opacity:1}
.qa-hint:hover{color:var(--ink);text-decoration:underline;text-underline-offset:2px}
.qa-hint:focus-visible{outline:2px solid var(--accent);outline-offset:3px;border-radius:2px}
.qa-hint[aria-pressed="true"]{
  color:var(--paper);background:var(--green);opacity:1;font-weight:600;
  padding:3px 9px;margin:-1px -9px 0 0;border-radius:999px;
}
.qa.is-handled{
  background:#dcecd5;
  border-color:rgba(62,107,80,.58);
  box-shadow:inset 4px 0 0 var(--green),0 1px 2px rgba(72,48,24,.04),0 14px 34px -26px rgba(62,107,80,.55);
}
.qa.is-handled:hover{border-color:rgba(62,107,80,.8)}
.qa.is-handled .num{background:var(--green);border-color:var(--green);color:var(--paper)}
.qa.is-handled .qa-a{border-left-color:rgba(62,107,80,.55)}
@keyframes complete-pop{
  0%{transform:scale(1)}
  35%{transform:scale(1.014)}
  70%{transform:scale(.998)}
  100%{transform:scale(1)}
}
@keyframes complete-ring{
  0%{box-shadow:0 0 0 0 rgba(62,107,80,.4)}
  100%{box-shadow:0 0 0 14px rgba(62,107,80,0)}
}
@keyframes hint-pop{
  0%{transform:scale(.7);opacity:0}
  60%{transform:scale(1.08);opacity:1}
  100%{transform:scale(1);opacity:1}
}
@keyframes status-pop{
  0%{transform:scale(1)}
  45%{transform:scale(1.1)}
  100%{transform:scale(1)}
}
.qa.just-completed{animation:complete-pop .52s cubic-bezier(.2,.9,.3,1.2)}
.qa.just-completed::after{
  content:"";position:absolute;inset:0;border-radius:inherit;pointer-events:none;
  animation:complete-ring .6s ease-out;
}
.qa.just-completed .qa-hint{animation:hint-pop .38s cubic-bezier(.2,.9,.3,1.2);transform-origin:100% 50%}
.review-status.status-pop{animation:status-pop .48s cubic-bezier(.2,.9,.3,1.2)}
.qa-a{margin:13px 0 0 40px;padding-left:17px;border-left:2px solid var(--accent-wash)}
.qa-a p{margin:0;font-size:1.01rem;line-height:1.74;color:var(--ink-soft)}
.qa-a p + p{margin-top:.7em}
.bullet{color:var(--gold);font-weight:600;margin-right:5px}
.qa-a.empty p{color:var(--muted);font-style:italic}
.quote{
  font-style:italic;
  box-shadow:inset 0 -0.5em 0 rgba(194,149,79,.2);
  -webkit-box-decoration-break:clone;box-decoration-break:clone;
}
.qa[hidden],.section[hidden],.doc[hidden],.toc-list[hidden],.doc-tab[hidden]{display:none}

/* Document summary */
.doc-summary{
  margin:0 0 34px;padding:18px 22px;
  border-left:3px solid var(--gold);border-radius:0 10px 10px 0;
  background:linear-gradient(90deg,rgba(194,149,79,.12),rgba(194,149,79,.02) 75%,transparent);
}
.summary-label{margin:0 0 6px;font-family:var(--mono);font-size:9.5px;letter-spacing:.14em;text-transform:uppercase;color:var(--accent-deep)}
.summary-text{margin:0;font-size:1.12rem;line-height:1.64;color:var(--ink-soft)}

/* Instructions callout */
.callout{
  background:linear-gradient(180deg,rgba(255,253,248,.85),rgba(255,253,248,.45));
  border:1px solid var(--line);border-left:3px solid var(--gold);
  border-radius:10px;padding:19px 23px;
}
.callout-label{margin:0 0 10px;font-family:var(--mono);font-size:10px;letter-spacing:.13em;text-transform:uppercase;color:var(--muted)}
.callout ul{margin:0;padding-left:18px;color:var(--ink-soft);font-size:.94rem}
.callout li{margin:5px 0;line-height:1.55}
.callout li::marker{color:var(--gold)}
.callout-note{margin:9px 0 0;font-family:var(--sans);font-size:11.5px;color:var(--muted)}

/* Footer + misc */
.foot{padding:26px 0 38px;border-top:1px solid var(--line);}
.foot p{margin:0;font-family:var(--sans);font-size:11.5px;line-height:1.7;color:var(--muted)}
.to-top{
  position:fixed;right:26px;bottom:26px;z-index:30;width:38px;height:38px;border-radius:50%;
  border:1px solid var(--line-strong);background:rgba(255,253,248,.9);color:var(--muted);
  display:flex;align-items:center;justify-content:center;cursor:pointer;
  opacity:0;pointer-events:none;transform:translateY(6px);transition:.2s ease;
  box-shadow:0 6px 18px -10px rgba(0,0,0,.4);
}
.to-top.show{opacity:1;pointer-events:auto;transform:none}
.to-top:hover{color:var(--accent);border-color:var(--accent)}
.to-top svg{width:15px;height:15px}
.confetti-canvas{position:fixed;inset:0;display:block;width:100vw;height:100vh;pointer-events:none;z-index:75}

@media (max-width:900px){
  .layout{grid-template-columns:1fr;gap:30px;padding-top:32px}
  body.split-view .layout{grid-template-columns:1fr;gap:22px}
  body.split-view .pdf-pane{position:static;height:68vh;min-height:430px}
  body.split-view main{max-width:760px}
  .sidebar{position:static;display:grid;grid-template-columns:1fr 1fr;gap:18px 26px;align-items:start}
  .search{grid-column:1/-1}
  .result-count{margin:0;grid-column:1/-1}
  .toc-label{display:none}
  .toc{gap:0}
  .toc-list{flex-direction:row;flex-wrap:wrap;gap:6px}
  .toc-link{border-left:0;border:1px solid var(--line);border-radius:999px;padding:5px 11px;font-size:11.5px;gap:6px}
  .toc-link.active{border-color:var(--accent);background:var(--accent-wash)}
  .side-note{display:none}
  .masthead{padding-top:46px}
}
@media (max-width:620px){
  .wrap{width:calc(100% - 32px)}
  .layout{padding-bottom:56px}
  .doc-tab{padding:11px 9px 10px;font-size:12.5px}
  .doc-tab .tab-count{display:none}
  .context-row{padding:7px 0 6px;gap:8px}
  .context-label{display:none}
  .collection-tab{font-size:12px}
  .context-option{font-size:10px;padding:3px 7px}
  .context-divider{display:none}
  .view-switch button{padding:4px 7px;font-size:8.5px}
  .round-progress{display:none}
  .tab-label .full{display:none}
  .tab-label .mini{display:inline}
  .print-btn span{display:none}
  .print-btn{padding:8px}
  .qa{padding:18px 17px;border-radius:10px}
  .qa-a{margin-left:0;padding-left:14px}
  .qa h3{font-size:1rem}
  .qa-hint{font-size:9px}
  .num{width:24px;height:24px;font-size:9px}
  .sidebar{grid-template-columns:1fr}
  .doc-meta > * + *::before{content:"";margin-right:0}
  .doc-meta{gap:4px 12px}
}
@media (prefers-reduced-motion:reduce){
  html{scroll-behavior:auto}
  *,*::before,*::after{animation:none!important;transition:none!important}
}
@media print{
  body{background:#fff;font-size:11pt}
  body::before,.tabbar,.sidebar,.progress,.to-top,.masthead .chips,.masthead .lede,.doc-note,.foot,.qa-hint,.review-status{display:none!important}
  .pdf-pane{display:none!important}
  .wrap{width:100%}
  .masthead{padding:0 0 16px}
  .layout{display:block;padding:0}
  .doc[hidden]{display:none}
  .qa{break-inside:avoid;box-shadow:none;border-color:#ccc;padding:10px 0;margin:0;border-width:0 0 1px}
  .qa:hover{transform:none;box-shadow:none}
  .section{margin-bottom:22px}
  .doc-head{margin-bottom:20px}
}
"""

JS = r"""
const tabs = Array.from(document.querySelectorAll('.doc-tab'));
const docs = Array.from(document.querySelectorAll('.doc'));
const collectionButtons = Array.from(document.querySelectorAll('.collection-tab'));
const sectionPicker = document.querySelector('.section-picker');
const sectionButtons = Array.from(document.querySelectorAll('.section-option'));
const draftButtons = Array.from(document.querySelectorAll('.draft-option'));
const draftGroups = Array.from(document.querySelectorAll('.draft-options'));
const tocLists = Array.from(document.querySelectorAll('.toc-list'));
const search = document.getElementById('search');
const resultCount = document.getElementById('resultCount');
const progress = document.getElementById('progress');
const toTop = document.querySelector('.to-top');
const pdfFrame = document.getElementById('pdfFrame');
const pdfName = document.getElementById('pdfName');
const pdfKicker = document.getElementById('pdfKicker');
const pdfOpen = document.getElementById('pdfOpen');
const viewButtons = Array.from(document.querySelectorAll('.view-switch button'));
const roundProgress = document.getElementById('roundProgress');
const reduceMotion = window.matchMedia ? window.matchMedia("(prefers-reduced-motion: reduce)").matches : false;
const HANDLED_KEY = "etsf25-question-handled-v1";
let handled = {};
try {
  const parsed = JSON.parse(localStorage.getItem(HANDLED_KEY) || "{}");
  handled = parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
} catch (e) {
  handled = {};
}

function activeDoc() {
  return document.querySelector('.doc:not([hidden])');
}

function updateCount() {
  const doc = activeDoc();
  const q = search.value.trim().toLowerCase();
  if (!doc) return;
  const cards = Array.from(doc.querySelectorAll('.qa'));
  const shown = cards.filter(card => !card.hidden).length;
  if (q) {
    resultCount.textContent = `${shown} of ${cards.length} questions match “${search.value.trim()}”`;
  } else {
    resultCount.textContent = '';
  }
}

function applySearch() {
  const doc = activeDoc();
  if (!doc) return;
  const q = search.value.trim().toLowerCase();
  doc.querySelectorAll('.qa').forEach(card => {
    card.hidden = Boolean(q) && !card.dataset.search.includes(q);
  });
  doc.querySelectorAll('.section').forEach(section => {
    const cards = Array.from(section.querySelectorAll('.qa'));
    section.hidden = cards.length > 0 && cards.every(card => card.hidden);
  });
  updateCount();
}

function updatePdf() {
  if (!pdfFrame) return;
  const doc = activeDoc();
  if (!doc) return;
  const pdf = doc.dataset.pdf || "";
  if (pdf) {
    if (pdfFrame.dataset.current !== pdf) {
      pdfFrame.dataset.current = pdf;
      pdfFrame.src = pdf + "#view=FitH";
    }
    if (pdfName) pdfName.textContent = doc.dataset.pdfName || "Draft PDF";
    if (pdfKicker) pdfKicker.textContent = (doc.dataset.contextTitle ? doc.dataset.contextTitle + " · " : "") + "source document";
    if (pdfOpen) {
      pdfOpen.href = pdf;
      pdfOpen.hidden = false;
    }
  } else {
    if (pdfFrame.dataset.current !== "") {
      pdfFrame.dataset.current = "";
      pdfFrame.src = "about:blank";
    }
    if (pdfName) pdfName.textContent = "No draft attached";
    if (pdfKicker) pdfKicker.textContent = "Source document";
    if (pdfOpen) pdfOpen.hidden = true;
  }
}

function saveHandled() {
  try { localStorage.setItem(HANDLED_KEY, JSON.stringify(handled)); } catch (e) {}
}

function questionKey(doc, number) {
  return doc + "|" + number;
}

function updateRoundProgress() {
  if (!roundProgress) return;
  const doc = activeDoc();
  if (!doc) return;
  const roundDocs = docs.filter(item => item.dataset.group === doc.dataset.group);
  const done = roundDocs.filter(item => item.classList.contains("is-complete")).length;
  roundProgress.textContent = done + " / " + roundDocs.length + " complete";
  roundProgress.classList.toggle("all-done", roundDocs.length > 0 && done === roundDocs.length);
}

function isRoundComplete(group) {
  const roundDocs = docs.filter(item => item.dataset.group === group);
  return roundDocs.length > 0 && roundDocs.every(item => item.classList.contains("is-complete"));
}

function launchConfetti(kind) {
  if (reduceMotion) return;
  if (window.__confettiCleanup) window.__confettiCleanup();

  const canvas = document.createElement("canvas");
  canvas.className = "confetti-canvas";
  canvas.setAttribute("aria-hidden", "true");
  document.body.appendChild(canvas);

  const ctx = canvas.getContext("2d");
  if (!ctx) { canvas.remove(); return; }

  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  const width = window.innerWidth;
  const height = window.innerHeight;
  canvas.width = Math.round(width * dpr);
  canvas.height = Math.round(height * dpr);
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);

  const colors = ["#3e6b50", "#6f9c7c", "#a63f27", "#c2954f", "#d98a6a", "#e8d3a5"];
  const big = kind === "round";
  const count = big ? 260 : 180;
  const duration = big ? 4200 : 3200;
  const pieces = Array.from({ length: count }, () => {
    const circle = Math.random() < 0.18;
    return {
      x: Math.random() * width,
      y: -20 - Math.random() * height * 0.6,
      w: 5 + Math.random() * 7,
      h: circle ? 0 : 8 + Math.random() * 10,
      vx: -0.6 + Math.random() * 1.2,
      vy: 1.8 + Math.random() * 3.4 + (big ? 0.5 : 0),
      rot: Math.random() * Math.PI * 2,
      vr: -0.18 + Math.random() * 0.36,
      sway: Math.random() * Math.PI * 2,
      swaySpeed: 0.015 + Math.random() * 0.03,
      color: colors[(Math.random() * colors.length) | 0],
      circle,
      alpha: 0.85 + Math.random() * 0.15
    };
  });

  const start = performance.now();
  let raf = 0;
  let done = false;

  function cleanup() {
    if (done) return;
    done = true;
    cancelAnimationFrame(raf);
    canvas.remove();
    window.removeEventListener("resize", onResize);
    if (window.__confettiCleanup === cleanup) window.__confettiCleanup = null;
  }

  function onResize() {
    cleanup();
  }

  window.addEventListener("resize", onResize);

  function frame(now) {
    const t = now - start;
    ctx.clearRect(0, 0, width, height);
    const fade = t > duration - 600 ? Math.max(0, (duration - t) / 600) : 1;

    for (const p of pieces) {
      p.vy += 0.035;
      p.sway += p.swaySpeed;
      p.x += p.vx + Math.sin(p.sway) * 0.9;
      p.y += p.vy;
      p.rot += p.vr;
      ctx.save();
      ctx.globalAlpha = p.alpha * fade;
      ctx.translate(p.x, p.y);
      ctx.rotate(p.rot);
      ctx.fillStyle = p.color;
      if (p.circle) {
        ctx.beginPath();
        ctx.arc(0, 0, p.w / 2, 0, Math.PI * 2);
        ctx.fill();
      } else {
        ctx.fillRect(-p.w / 2, -p.h / 2, p.w, p.h);
      }
      ctx.restore();
    }

    if (t < duration) {
      raf = requestAnimationFrame(frame);
    } else {
      cleanup();
    }
  }

  window.__confettiCleanup = cleanup;
  raf = requestAnimationFrame(frame);
  window.setTimeout(cleanup, duration + 500);
}

function applyHandled() {
  docs.forEach(doc => {
    const cards = Array.from(doc.querySelectorAll(".qa"));
    let done = 0;

    cards.forEach(card => {
      const isHandled = handled[questionKey(doc.dataset.doc, card.dataset.q)] === true;
      card.classList.toggle("is-handled", isHandled);
      if (isHandled) done += 1;

      const hint = card.querySelector(".qa-hint");
      if (hint) {
        hint.setAttribute("aria-pressed", String(isHandled));
        hint.textContent = isHandled ? "Completed" : "Click to complete";
        hint.setAttribute("aria-label", isHandled
          ? "Question " + card.dataset.q + " completed — click to mark as not handled"
          : "Question " + card.dataset.q + " — click to mark as handled");
        hint.title = isHandled ? "Click to mark as not handled" : "Click to mark as handled";
      }
    });

    const complete = cards.length > 0 && done === cards.length;
    doc.classList.toggle("is-complete", complete);

    const status = doc.querySelector(".review-status");
    const label = doc.querySelector(".review-status-label");
    if (label) label.textContent = complete ? "Complete" : done + " / " + cards.length + " handled";
    if (status) status.setAttribute("aria-label", complete ? "All questions handled — review complete" : done + " of " + cards.length + " questions handled");

    const tab = tabs.find(item => item.dataset.target === doc.dataset.doc);
    if (tab) tab.classList.toggle("is-complete", complete);
  });

  updateRoundProgress();
}

function syncView() {
  const mode = document.body.classList.contains("split-view") ? "split" : "reader";
  viewButtons.forEach(button => {
    button.setAttribute("aria-pressed", String(button.dataset.view === mode));
  });
}

function setView(mode) {
  document.body.classList.toggle("split-view", mode === "split");
  syncView();
  if (mode === "split") updatePdf();
}

function setActiveDoc(slug, { scroll = false } = {}) {
  const doc = docs.find(item => item.dataset.doc === slug) || docs[0];
  if (!doc) return;
  const group = doc.dataset.group;
  const collection = doc.dataset.collection;
  const section = doc.dataset.section;

  tabs.forEach(tab => {
    tab.hidden = tab.dataset.group !== group;
    tab.setAttribute('aria-selected', String(tab.dataset.target === doc.dataset.doc));
  });
  collectionButtons.forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.collection === collection));
  });
  if (sectionPicker) {
    sectionPicker.hidden = collection !== "essays";
  }
  sectionButtons.forEach(button => {
    button.hidden = button.dataset.collection !== collection;
    button.setAttribute('aria-pressed', String(button.dataset.collection === collection && button.dataset.section === section));
  });
  draftGroups.forEach(groupEl => {
    groupEl.hidden = !(groupEl.dataset.collection === collection && groupEl.dataset.section === section);
  });
  draftButtons.forEach(button => {
    button.setAttribute('aria-pressed', String(button.dataset.group === group));
  });
  docs.forEach(item => { item.hidden = item !== doc; });
  tocLists.forEach(list => { list.hidden = list.dataset.doc !== doc.dataset.doc; });
  updatePdf();
  updateRoundProgress();
  if (search.value) { search.value = ''; }
  resultCount.textContent = '';
  applySearch();
  if (scroll) window.scrollTo({ top: 0, behavior: 'smooth' });
  updateActiveSection();
  try { history.replaceState(null, '', '#' + doc.dataset.route); } catch (e) {}
}

function updateActiveSection() {
  const doc = activeDoc();
  if (!doc) return;
  const sections = Array.from(doc.querySelectorAll('.section')).filter(section => section.querySelector('.qa'));
  if (!sections.length) return;
  const offset = 120;
  let current = sections[0];
  for (const section of sections) {
    if (section.getBoundingClientRect().top <= offset) current = section;
    else break;
  }
  const list = tocLists.find(l => l.dataset.doc === doc.dataset.doc);
  if (!list) return;
  list.querySelectorAll('.toc-link').forEach(link => {
    link.classList.toggle('active', current && link.dataset.section === current.id);
  });
}

tabs.forEach(tab => {
  tab.addEventListener('click', () => setActiveDoc(tab.dataset.target, { scroll: true }));
});

collectionButtons.forEach(button => {
  button.addEventListener('click', () => {
    const first = docs.find(item => item.dataset.collection === button.dataset.collection);
    if (first) setActiveDoc(first.dataset.doc, { scroll: true });
  });
});

sectionButtons.forEach(button => {
  button.addEventListener('click', () => {
    const first = docs.find(item => item.dataset.collection === button.dataset.collection && item.dataset.section === button.dataset.section);
    if (first) setActiveDoc(first.dataset.doc, { scroll: true });
  });
});

draftButtons.forEach(button => {
  button.addEventListener('click', () => {
    const first = docs.find(item => item.dataset.group === button.dataset.group);
    if (first) setActiveDoc(first.dataset.doc, { scroll: true });
  });
});

docs.forEach(doc => {
  doc.querySelectorAll(".qa").forEach(card => {
    let origin = null;

    card.addEventListener("pointerdown", event => {
      origin = { x: event.clientX, y: event.clientY };
    });

    card.addEventListener("click", event => {
      if (event.detail !== 0 && origin) {
        const moved = Math.abs(event.clientX - origin.x) > 6 || Math.abs(event.clientY - origin.y) > 6;
        if (moved) return;
      }
      if (window.getSelection && String(window.getSelection()).trim()) return;

      const key = questionKey(doc.dataset.doc, card.dataset.q);
      const marking = !handled[key];
      const wasDocComplete = doc.classList.contains("is-complete");
      const wasRoundComplete = isRoundComplete(doc.dataset.group);

      if (marking) handled[key] = true;
      else delete handled[key];
      saveHandled();
      applyHandled();

      if (marking && !reduceMotion) {
        const justCompleted = doc.classList.contains("is-complete") && !wasDocComplete;
        const roundJustCompleted = justCompleted && isRoundComplete(doc.dataset.group) && !wasRoundComplete;

        card.classList.remove("just-completed");
        void card.offsetWidth;
        card.classList.add("just-completed");
        window.clearTimeout(card._completeTimer);
        card._completeTimer = window.setTimeout(() => card.classList.remove("just-completed"), 700);

        if (justCompleted) {
          const status = doc.querySelector(".review-status");
          if (status) {
            status.classList.remove("status-pop");
            void status.offsetWidth;
            status.classList.add("status-pop");
            window.clearTimeout(status._popTimer);
            status._popTimer = window.setTimeout(() => status.classList.remove("status-pop"), 560);
          }
          launchConfetti(roundJustCompleted ? "round" : "review");
        }

        if (navigator.vibrate) {
          try {
            navigator.vibrate(justCompleted ? (roundJustCompleted ? [14, 45, 14, 45, 24] : [10, 30, 14]) : 8);
          } catch (e) {}
        }
      }
    });
  });
});

window.addEventListener("hashchange", () => {
  let route = (location.hash || "").replace("#", "");
  try { route = decodeURIComponent(route); } catch (e) {}
  const doc = docs.find(item => item.dataset.route === route) || docs.find(item => item.dataset.doc === route);
  if (!doc) return;
  const current = activeDoc();
  if (!current || current.dataset.doc !== doc.dataset.doc) setActiveDoc(doc.dataset.doc);
});

window.addEventListener("storage", event => {
  if (event.key !== HANDLED_KEY) return;
  try {
    const parsed = JSON.parse(event.newValue || "{}");
    handled = parsed && typeof parsed === "object" && !Array.isArray(parsed) ? parsed : {};
  } catch (e) {
    handled = {};
  }
  applyHandled();
});

viewButtons.forEach(button => {
  button.addEventListener('click', () => setView(button.dataset.view));
});

search.addEventListener('input', applySearch);
search.addEventListener('keydown', event => {
  if (event.key === 'Escape') {
    search.value = '';
    applySearch();
    search.blur();
  }
});

document.addEventListener('keydown', event => {
  const typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
  if (event.key === '/' && !typing) {
    event.preventDefault();
    search.focus();
  }
});

let ticking = false;
function onScroll() {
  if (ticking) return;
  ticking = true;
  requestAnimationFrame(() => {
    const docHeight = document.documentElement.scrollHeight - window.innerHeight;
    const pct = docHeight > 0 ? (window.scrollY / docHeight) * 100 : 0;
    progress.style.width = Math.min(100, Math.max(0, pct)) + '%';
    toTop.classList.toggle('show', window.scrollY > 700);
    updateActiveSection();
    ticking = false;
  });
}
window.addEventListener('scroll', onScroll, { passive: true });
window.addEventListener('resize', onScroll);

toTop.addEventListener('click', () => window.scrollTo({ top: 0, behavior: 'smooth' }));
document.querySelector('.print-btn').addEventListener('click', () => window.print());

const rawInitial = (location.hash || '').replace('#', '');
let initial = rawInitial;
try { initial = decodeURIComponent(rawInitial); } catch (e) {}
const initialDoc = docs.find(doc => doc.dataset.route === initial) || docs.find(doc => doc.dataset.doc === initial);
setActiveDoc(initialDoc ? initialDoc.dataset.doc : docs[0].dataset.doc);
applyHandled();
syncView();
onScroll();
"""


def review_body(sections):
    return tuple(
        (q["number"], q["question"], tuple(q["answers"]))
        for section in sections
        for q in section["questions"]
    )


def main():
    collections = discover_collections()
    if not collections:
        raise SystemExit(f"No reviews found under {REVIEWS}")

    docs_html = []
    tocs_html = []
    all_docs = []
    all_questions = 0
    all_words = 0

    for collection in collections:
        for section in collection["sections"]:
            for draft in section["drafts"]:
                seen_bodies = {}
                for index, doc in enumerate(draft["docs"], start=1):
                    sections = parse(doc["path"])
                    body = review_body(sections)
                    if body in seen_bodies:
                        print(
                            f"warning: {doc['relative']} has the same answers as {seen_bodies[body]}",
                            file=sys.stderr,
                        )
                    else:
                        seen_bodies[body] = doc["relative"]

                    html_doc, questions, words = render_doc(doc, sections, index)
                    doc["index"] = index
                    doc["count"] = len(questions)
                    docs_html.append(html_doc)
                    tocs_html.append(render_toc(doc, sections))
                    all_questions += len(questions)
                    all_words += words
                    all_docs.append(doc)

    if not all_docs:
        raise SystemExit(f"No review files found under {REVIEWS}")

    first_group = all_docs[0]["group"]

    tabs_html = "\n".join(
        (
            f'<button class="doc-tab" id="tab-{doc["slug"]}" role="tab" '
            f'aria-controls="doc-{doc["slug"]}" aria-selected="false" '
            f'data-target="{doc["slug"]}" data-group="{doc["group"]}" '
            f'data-route="{html.escape(doc["route"], quote=True)}"'
            + (" hidden" if doc["group"] != first_group else "")
            + ">"
            f'<span class="tab-num">{doc["index"]:02d}</span>'
            f'<span class="tab-label"><span class="full">{html.escape(doc["tab"])}</span>'
            f'<span class="mini">{html.escape(doc["short"])}</span></span>'
            f'<span class="tab-count">{doc["count"]}</span>'
            "</button>"
        )
        for doc in all_docs
    )

    collection_buttons = "".join(
        f'<button class="collection-tab" type="button" data-collection="{collection["slug"]}" '
        f'aria-pressed="{str(i == 0).lower()}">{html.escape(collection["title"])}</button>'
        for i, collection in enumerate(collections)
    )

    essay_sections = [
        section
        for collection in collections
        if collection["slug"] == "essays"
        for section in collection["sections"]
    ]
    if essay_sections:
        section_buttons = "".join(
            f'<button class="context-option section-option" type="button" '
            f'data-collection="essays" data-section="{section["slug"]}" aria-pressed="false">'
            f'{html.escape(section["title"])}</button>'
            for section in essay_sections
        )
        section_picker = (
            '<div class="context-group section-picker" data-collection="essays" hidden>'
            '<span class="context-label">Essay</span>'
            f'<div class="section-options">{section_buttons}</div>'
            "</div>"
        )
    else:
        section_picker = ""

    draft_groups = []
    for collection in collections:
        for section in collection["sections"]:
            draft_buttons = "".join(
                f'<button class="context-option draft-option" type="button" '
                f'data-group="{draft["group"]}" data-collection="{collection["slug"]}" '
                f'data-section="{section["slug"]}" '
                f'aria-pressed="{str(draft["group"] == first_group).lower()}">'
                f'{html.escape(draft["title"])}</button>'
                for draft in section["drafts"]
            )
            hidden = "" if any(draft["group"] == first_group for draft in section["drafts"]) else " hidden"
            draft_groups.append(
                f'<div class="draft-options" data-collection="{collection["slug"]}" '
                f'data-section="{section["slug"]}"{hidden}>{draft_buttons}</div>'
            )

    navigation_controls = (
        '<div class="collection-switch" role="group" aria-label="Collection">'
        f"{collection_buttons}</div>"
        '<span class="context-divider" aria-hidden="true"></span>'
        f"{section_picker}"
        '<div class="context-group draft-picker">'
        '<span class="context-label">Draft</span>'
        f'<div class="draft-options-wrap">{"".join(draft_groups)}</div>'
        "</div>"
    )

    initial_pdf_doc = next((doc for doc in all_docs if doc["pdf"]), None)
    has_pdf = initial_pdf_doc is not None

    view_switch = ""
    if has_pdf:
        view_switch = (
            '<div class="view-switch" role="group" aria-label="View mode">'
            '<button type="button" data-view="reader" aria-pressed="false">Read</button>'
            '<button type="button" data-view="split" aria-pressed="true">Compare</button>'
            "</div>"
        )

        pdf_pane_html = f'''<aside class="pdf-pane" id="pdfPane" aria-label="Draft PDF">
    <div class="pdf-head">
      <div>
        <p class="pdf-kicker" id="pdfKicker">{html.escape(initial_pdf_doc["context_title"])} · source document</p>
        <p class="pdf-name" id="pdfName">{html.escape(initial_pdf_doc["pdf_name"])}</p>
      </div>
      <a class="pdf-open" id="pdfOpen" href="{initial_pdf_doc["pdf"]}" target="_blank" rel="noopener">Open PDF
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M14 3h7v7"/><path d="M21 3 10 14"/><path d="M21 14v5a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5"/></svg>
      </a>
    </div>
    <div class="pdf-frame">
      <iframe id="pdfFrame" title="Draft PDF" src="{initial_pdf_doc["pdf"]}#view=FitH"></iframe>
    </div>
  </aside>'''
    else:
        pdf_pane_html = ""

    source_list = " · ".join(
        f'<code>{html.escape(doc["relative"])}</code>' for doc in all_docs
    )
    css = CSS
    js = JS

    page = []
    page.append(
        """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="light">
<title>ETSF25 · Peer reviews</title>
<meta name="description" content="Peer reviews for the ETSF25 project and essay drafts, formatted for reading.">
<meta name="theme-color" content="#f2ecdf">
<link rel="icon" href="favicon.svg" type="image/svg+xml">
<meta property="og:title" content="ETSF25 · Peer reviews">
<meta property="og:description" content="Peer reviews for the ETSF25 project and essay drafts, formatted for reading.">
<meta property="og:type" content="website">
<style>"""
    )
    page.append(css)
    page.append(
        """</style>
</head>
<body"""
        + (' class="split-view"' if has_pdf else '')
        + """>
"""
        + (
            '<script>if(window.matchMedia("(max-width: 900px)").matches)'
            'document.body.classList.remove("split-view");</script>\n'
            if has_pdf
            else ""
        )
        + """<div class="progress" id="progress"></div>
<header class="masthead">
  <div class="wrap">
    <p class="kicker"><span class="dot"></span>ETSF25 · Draft feedback</p>
    <h1>Peer reviews,<br><em>set to read.</em></h1>
    <p class="lede">Written feedback on the ETSF25 project and essay drafts, lifted out of plain text and laid out question by question.</p>
    <div class="chips">
      <span class="chip accent">"""
        + str(len(all_docs))
        + """ reviews</span>
      <span class="chip">"""
        + str(all_questions)
        + """ questions</span>
      <span class="chip">~"""
        + f"{all_words:,}"
        + """ words</span>
      <span class="chip">Press <code>/</code> to search</span>
    </div>
  </div>
</header>

<div class="tabbar">
  <div class="wrap">
    <div class="context-row">
      """
        + navigation_controls
        + """
      <div class="round-actions">
        <span class="round-progress" id="roundProgress" aria-live="polite"></span>
        """
        + view_switch
        + """
      </div>
    </div>
    <div class="tabbar-inner">
      <div class="tabs" role="tablist" aria-label="Reviews in this draft">
        """
        + tabs_html
        + """
      </div>
      <button class="print-btn" type="button" aria-label="Print or save as PDF">
        <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M6 9V2h12v7"/><path d="M6 18H4a2 2 0 0 1-2-2v-5a2 2 0 0 1 2-2h16a2 2 0 0 1 2 2v5a2 2 0 0 1-2 2h-2"/><rect x="6" y="14" width="12" height="8"/></svg>
        <span>Print / PDF</span>
      </button>
    </div>
  </div>
</div>

<div class="wrap layout">
  <aside class="sidebar">
    <label class="search" for="search">
      <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
      <input id="search" type="search" placeholder="Search this review…" autocomplete="off" spellcheck="false">
      <kbd>/</kbd>
    </label>
    <p class="result-count" id="resultCount" aria-live="polite"></p>
    <div class="toc">
      <p class="toc-label">In this document</p>
      """
        + "\n".join(tocs_html)
        + """
    </div>
    <p class="side-note">Generated from the original <code>.txt</code> files. Text is unchanged — only the presentation is new.</p>
  </aside>
  """
        + pdf_pane_html
        + """
  <main>
    """
        + "\n".join(docs_html)
        + """
  </main>
</div>

<footer class="foot">
  <div class="wrap">
    <p>Source files: """
        + source_list
        + """.<br>
    Compiled 8 December 2026. <kbd>/</kbd> to search, <kbd>Esc</kbd> to clear.</p>
  </div>
</footer>

<button class="to-top" type="button" aria-label="Back to top">
  <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m18 15-6-6-6 6"/></svg>
</button>

<script>"""
    )
    page.append(js)
    page.append("</script>\n</body>\n</html>\n")

    output = ROOT / "index.html"
    output.write_text("".join(page), encoding="utf-8")
    print(f"wrote {output} ({output.stat().st_size:,} bytes, {all_questions} questions)")


if __name__ == "__main__":
    main()
