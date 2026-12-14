#!/usr/bin/env python3
"""Final packaging step for seo-page-team.

Usage: python3 package.py --project P --slug S [--force]

Refuses unless out/S/qa.json has "pass": true (or --force). Writes page.html,
page.md, schema.jsonld, meta.json, links.csv, llms-line.txt,
CHECK-BEFORE-PUBLISHING.md and qa-report.md into out/S/.

Python 3.9, standard library only. Never writes absolute paths into outputs.
"""

import argparse
import csv
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from urllib.parse import urljoin

CONFIG_NAME = "seo-team.config.json"

FORCE_WARNING = (
    "WARNING: QA DID NOT PASS. This package was built with --force. "
    "Do not publish it until every failing check in qa-report.md is fixed."
)

VOID_TAGS = {
    "br", "img", "hr", "input", "meta", "link", "area", "base", "col", "embed",
    "source", "track", "wbr", "param",
}
SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "head", "nav", "footer", "header"}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
PARA_TAGS = {
    "p", "div", "section", "article", "main", "aside", "figure", "figcaption",
    "details", "summary", "form", "address", "dd", "dt",
}
INLINE_TAGS = {"strong": ("**", "**"), "b": ("**", "**"), "em": ("*", "*"), "i": ("*", "*")}


def die(msg, code=2):
    sys.stderr.write(msg + "\n")
    sys.exit(code)


def load_json(path, what, required=True, default=None):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        if required:
            die("Missing %s" % what)
        return default
    except ValueError as exc:
        die("Cannot parse %s: %s" % (what, exc))


def read_text(path):
    with open(path, "r", encoding="utf-8") as fh:
        return fh.read()


def write_text(path, text):
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


# --------------------------------------------------------------------------
# HTML to Markdown
# --------------------------------------------------------------------------

class MdParser(HTMLParser):
    """Walks the visible body and produces Markdown blocks plus page facts."""

    def __init__(self, base_url):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.base = base_url
        self.stack = []
        self.skip = 0
        self.title = ""
        self.in_title = False
        self.meta = {}
        self.h1 = None
        self.words = 0
        self.blocks = []
        self.buf = []
        self.plain = []
        self.heading = None
        self.lists = []  # [kind, counter]
        self.list_lines = []
        self.prefix = None
        self.quote = 0
        self.table = None
        self.row = None
        self.in_cell = False
        self.cell_th = False
        self.row_all_th = True
        self.inline = []  # (tag, closer, index)
        self.lead_strip = False
        self.pre = None

    # -- helpers
    def _abs(self, url):
        url = (url or "").strip()
        if not url or url.startswith(("mailto:", "tel:", "javascript:", "data:")):
            return url
        return urljoin(self.base, url)

    def _text(self):
        return re.sub(r"\s+", " ", "".join(self.buf)).strip()

    def _reset_inline(self):
        self.buf = []
        self.inline = []
        self.lead_strip = False

    def _flush_para(self):
        text = self._text()
        self._reset_inline()
        if not text:
            return
        if self.lists:
            depth = len(self.lists)
            if self.prefix is not None:
                line = self.prefix + text
                self.prefix = None
            else:
                line = "  " * depth + text
            self.list_lines.append(line)
        elif self.quote:
            self.blocks.append("> " + text)
        else:
            self.blocks.append(text)

    def _open_inline(self, tag, opener, closer):
        self.buf.append(opener)
        self.inline.append((tag, closer, len(self.buf) - 1))
        self.lead_strip = True

    def _close_inline(self, tag):
        for i in range(len(self.inline) - 1, -1, -1):
            if self.inline[i][0] == tag:
                _t, closer, idx = self.inline[i]
                del self.inline[i:]
                if idx >= len(self.buf):
                    return
                inner = "".join(self.buf[idx + 1:])
                head = self.buf[:idx]
                if not inner.strip():
                    self.buf = head
                    return
                stripped = inner.rstrip()
                trailing = inner[len(stripped):]
                self.buf = head + [self.buf[idx], stripped, closer] + ([trailing] if trailing else [])
                return

    def _emit_table(self):
        rows = [r for r in (self.table or []) if r]
        self.table = None
        if not rows:
            return
        width = max(len(r) for r in rows)
        rows = [r + [""] * (width - len(r)) for r in rows]
        lines = ["| " + " | ".join(rows[0]) + " |", "| " + " | ".join(["---"] * width) + " |"]
        for r in rows[1:]:
            lines.append("| " + " | ".join(r) + " |")
        self.blocks.append("\n".join(lines))

    # -- parser callbacks
    def handle_starttag(self, tag, attrs):
        attrd = dict((k, v if v is not None else "") for k, v in attrs)
        if tag == "title":
            self.in_title = True
        if tag == "meta":
            key = (attrd.get("name") or attrd.get("property") or "").lower()
            if key and "content" in attrd and key not in self.meta:
                self.meta[key] = attrd["content"]
        if tag in VOID_TAGS:
            if self.skip == 0:
                self._void(tag, attrd)
            return
        is_skip = tag in SKIP_TAGS or "hidden" in attrd
        self.stack.append((tag, is_skip))
        if is_skip:
            self.skip += 1
            return
        if self.skip:
            return
        self._start(tag, attrd)

    def _void(self, tag, attrd):
        if tag == "br":
            self.buf.append(" ")
        elif tag == "hr":
            if not self.in_cell:
                self._flush_para()
                self.blocks.append("---")
        elif tag == "img":
            src = self._abs(attrd.get("src", ""))
            if src:
                alt = re.sub(r"\s+", " ", attrd.get("alt", "")).strip()
                self.buf.append("![%s](%s)" % (alt, src))

    def _start(self, tag, attrd):
        if self.pre is not None:
            return
        if tag in HEADING_TAGS:
            self._flush_para()
            self.heading = int(tag[1])
            self.plain = []
        elif tag in ("ul", "ol"):
            self._flush_para()
            self.lists.append([tag, 0])
        elif tag == "li":
            self._flush_para()
            if self.lists:
                self.lists[-1][1] += 1
                kind, n = self.lists[-1]
                bullet = "- " if kind == "ul" else "%d. " % n
                self.prefix = "  " * (len(self.lists) - 1) + bullet
            else:
                self.prefix = "- "
        elif tag == "blockquote":
            self._flush_para()
            self.quote += 1
        elif tag == "pre":
            self._flush_para()
            self.pre = []
        elif tag == "table":
            self._flush_para()
            self.table = []
        elif tag == "tr":
            self.row = []
            self.row_all_th = True
        elif tag in ("td", "th"):
            self._flush_para()
            self.in_cell = True
            self.cell_th = tag == "th"
        elif tag in PARA_TAGS:
            if self.in_cell:
                self.buf.append(" ")
            else:
                self._flush_para()
        elif tag in INLINE_TAGS:
            op, cl = INLINE_TAGS[tag]
            self._open_inline(tag, op, cl)
        elif tag == "code":
            self._open_inline(tag, "`", "`")
        elif tag == "a":
            href = self._abs(attrd.get("href", ""))
            if href:
                self._open_inline("a", "[", "](%s)" % href)

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        idx = None
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                idx = i
                break
        if idx is None:
            return
        was_skipped = self.skip > 0
        popped = self.stack[idx:]
        del self.stack[idx:]
        for _t, sk in popped:
            if sk:
                self.skip -= 1
        if was_skipped and self.skip > 0:
            return
        # the closing element itself was skipped content when it is flagged skip
        if popped[0][1]:
            return
        self._end(tag)

    def _end(self, tag):
        if tag == "pre" and self.pre is not None:
            code = "".join(self.pre).strip("\n")
            self.pre = None
            if code:
                self.blocks.append("```\n" + code + "\n```")
            return
        if self.pre is not None:
            return
        if tag in HEADING_TAGS and self.heading:
            text = self._text()
            plain = re.sub(r"\s+", " ", "".join(self.plain)).strip()
            self._reset_inline()
            if text:
                self.blocks.append("#" * self.heading + " " + text)
                if self.heading == 1 and self.h1 is None:
                    self.h1 = plain
            self.heading = None
        elif tag in ("ul", "ol"):
            self._flush_para()
            if self.lists:
                self.lists.pop()
            if not self.lists and self.list_lines:
                self.blocks.append("\n".join(self.list_lines))
                self.list_lines = []
        elif tag == "li":
            self._flush_para()
            self.prefix = None
        elif tag == "blockquote":
            self._flush_para()
            self.quote = max(0, self.quote - 1)
        elif tag in ("td", "th"):
            text = self._text().replace("|", "\\|")
            self._reset_inline()
            if self.row is not None:
                self.row.append(text)
            if not self.cell_th:
                self.row_all_th = False
            self.in_cell = False
        elif tag == "tr":
            if self.table is not None and self.row:
                self.table.append(self.row)
            self.row = None
        elif tag == "table":
            self._emit_table()
        elif tag in PARA_TAGS:
            if self.in_cell:
                self.buf.append(" ")
            else:
                self._flush_para()
        elif tag in INLINE_TAGS or tag in ("code", "a"):
            self._close_inline(tag)

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return
        if self.skip:
            return
        if self.pre is not None:
            self.pre.append(data)
            self.words += len(data.split())
            return
        self.words += len(data.split())
        if self.lead_strip:
            data = data.lstrip()
            if data:
                self.lead_strip = False
        self.buf.append(data)
        if self.heading:
            self.plain.append(data)

    def close(self):
        HTMLParser.close(self)
        self._flush_para()
        if self.list_lines:
            self.blocks.append("\n".join(self.list_lines))
            self.list_lines = []
        if self.table:
            self._emit_table()


def parse_md(html_text, base_url):
    p = MdParser(base_url)
    p.feed(html_text)
    p.close()
    return p


# --------------------------------------------------------------------------
# page.html
# --------------------------------------------------------------------------

CANONICAL_RE = re.compile(r"<link\b[^>]*\brel\s*=\s*[\"']?canonical[\"']?[^>]*>[ \t]*\r?\n?", re.I)
LDJSON_RE = re.compile(
    r"<script\b[^>]*\btype\s*=\s*[\"']?application/ld\+json[\"']?[^>]*>.*?</script>[ \t]*\r?\n?",
    re.I | re.S,
)


def build_page_html(draft, canonical, schema_obj):
    text = CANONICAL_RE.sub("", draft)
    text = LDJSON_RE.sub("", text)
    ld = json.dumps(schema_obj, indent=2, ensure_ascii=False).replace("</", "<\\/")
    block = (
        '  <link rel="canonical" href="%s">\n'
        '  <script type="application/ld+json">\n%s\n  </script>\n'
        % (html.escape(canonical, quote=True), ld)
    )
    m = re.search(r"</head\s*>", text, re.I)
    if m:
        i = m.start()
        # keep the indentation of the closing tag line intact
        line_start = text.rfind("\n", 0, i) + 1
        if text[line_start:i].strip() == "":
            i = line_start
            return text[:i] + block + text[i:]
        return text[:i] + "\n" + block + text[i:]
    m = re.search(r"<head\b[^>]*>", text, re.I)
    if m:
        return text[:m.end()] + "\n" + block + text[m.end():]
    m = re.search(r"<html\b[^>]*>", text, re.I)
    if m:
        return text[:m.end()] + "\n<head>\n" + block + "</head>\n" + text[m.end():]
    return "<head>\n" + block + "</head>\n" + text


# --------------------------------------------------------------------------
# Reports
# --------------------------------------------------------------------------

def cell(text):
    return re.sub(r"\s+", " ", str(text if text is not None else "")).replace("|", "\\|").strip()


def round_number(name):
    m = re.match(r"qa-round-(\d+)\.json$", name)
    return int(m.group(1)) if m else None


def count_status(qa, status):
    return sum(1 for c in qa.get("checks", []) if c.get("status") == status)


def build_qa_report(out_dir, final_qa, force_note):
    rounds = []
    for name in os.listdir(out_dir):
        n = round_number(name)
        if n is not None:
            rounds.append((n, load_json(os.path.join(out_dir, name), name)))
    rounds.sort(key=lambda x: x[0])
    sections = list(rounds)
    final_pass = bool(final_qa.get("pass"))
    final_round = final_qa.get("round")
    last = rounds[-1] if rounds else None
    same = last is not None and (final_round == last[0] or final_qa == last[1])
    if not same:
        n = final_round if isinstance(final_round, int) else (last[0] + 1 if last else 1)
        sections.append((n, final_qa))
    parts = ["%s." % ("%d round" % len(sections) + ("s" if len(sections) != 1 else ""))]
    for n, qa in sections:
        parts.append("Round %d: %d fails." % (n, count_status(qa, "fail")))
    parts.append("Final: %s." % ("PASS" if final_pass else "FAIL"))
    lines = []
    if force_note:
        lines += ["**%s**" % FORCE_WARNING, ""]
    lines += ["# QA report", "", " ".join(parts), ""]
    order = {"fail": 0, "warn": 1, "pass": 2}
    for n, qa in sections:
        lines += ["## Round %d: %s" % (n, "PASS" if qa.get("pass") else "FAIL"), ""]
        checks = sorted(qa.get("checks", []), key=lambda c: order.get(c.get("status"), 3))
        if not checks:
            lines += ["No checks recorded.", ""]
            continue
        lines += ["| Check | Status | Where | Detail |", "| --- | --- | --- | --- |"]
        for c in checks:
            lines.append("| %s | %s | %s | %s |" % (
                cell(c.get("id")), cell(c.get("status")), cell(c.get("where")), cell(c.get("detail"))))
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def bullet_or_none(items):
    return items if items else ["None."]


def build_check_file(force_note, to_check, qa, research, incoming):
    lines = []
    if force_note:
        lines += ["**%s**" % FORCE_WARNING, ""]
    lines += ["# Check before publishing", ""]

    lines += ["## Claims left out (not in the facts file)", ""]
    items = []
    for c in to_check:
        items.append("- **%s**: %s Where: %s." % (
            c.get("claim", ""), str(c.get("why", "")).rstrip(".") + ".", c.get("where", "unknown")))
    lines += bullet_or_none(items) + [""]

    lines += ["## QA warnings", ""]
    items = []
    for c in qa.get("checks", []):
        if c.get("status") == "warn":
            items.append("- `%s` (%s): %s" % (c.get("id", ""), c.get("where", ""), c.get("detail", "")))
    lines += bullet_or_none(items) + [""]

    lines += ["## Research limits", ""]
    items = ["- %s" % x for x in research.get("limits", []) or []]
    tools = research.get("tools_used", []) or []
    items.append("- Tools used: %s" % (", ".join(tools) if tools else "none recorded"))
    lines += items + [""]

    lines += ["## Edits to make on other pages", ""]
    items = []
    for inc in incoming:
        items.append("- On `%s` (anchor: %s):" % (inc.get("source_page", ""), inc.get("anchor", "")))
        items.append("  - Change: %s" % inc.get("sentence", ""))
        items.append("  - To: %s" % inc.get("new_sentence", ""))
    lines += bullet_or_none(items) + [""]

    lines += [
        "## Before you publish",
        "",
        "- Check every price and date on the page against the live site.",
        "- View the page on a phone.",
        "- Test the JSON-LD in a rich results tester.",
        "- If you publish the .md twin, serve it with a canonical Link header that points to the HTML page.",
        "",
    ]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------

def main(argv=None):
    ap = argparse.ArgumentParser(description="Package a finished page for publishing.")
    ap.add_argument("--project", required=True)
    ap.add_argument("--slug", required=True)
    ap.add_argument("--force", action="store_true", help="package even when QA did not pass")
    args = ap.parse_args(argv)

    cfg = load_json(os.path.join(args.project, CONFIG_NAME), CONFIG_NAME)
    domain = (cfg.get("domain") or "").rstrip("/")
    out_dir = os.path.join(args.project, cfg.get("output_dir") or "out", args.slug)
    brief = load_json(os.path.join(out_dir, "brief.json"), "brief.json for slug %s" % args.slug)
    url_path = brief.get("url_path")
    if not url_path:
        die("brief.json has no url_path")

    qa = load_json(os.path.join(out_dir, "qa.json"), "qa.json", required=False, default=None)
    passed = bool(qa and qa.get("pass") is True)
    if not passed and not args.force:
        sys.stderr.write(
            "Refusing to package: qa.json %s. Fix the failing checks and run qa again, "
            "or pass --force to package anyway.\n"
            % ("is missing" if qa is None else "does not have pass: true")
        )
        return 1
    force_note = not passed
    if qa is None:
        qa = {"pass": False, "checks": []}

    draft_path = os.path.join(out_dir, "draft.html")
    if not os.path.isfile(draft_path):
        die("Missing draft.html")
    draft = read_text(draft_path)
    schema_obj = load_json(os.path.join(out_dir, "schema.json"), "schema.json")
    to_check = load_json(os.path.join(out_dir, "to-check.json"), "to-check.json", False, []) or []
    research = load_json(os.path.join(out_dir, "research.json"), "research.json", False, {}) or {}
    links = load_json(os.path.join(out_dir, "links.json"), "links.json", False, {}) or {}
    outgoing = links.get("outgoing", []) or []
    incoming = links.get("incoming", []) or []

    canonical = domain + url_path
    written = []

    def put(name, text):
        write_text(os.path.join(out_dir, name), text)
        written.append(name)

    # page.html and schema.jsonld
    put("page.html", build_page_html(draft, canonical, schema_obj))
    ld_pretty = json.dumps(schema_obj, indent=2, ensure_ascii=False) + "\n"
    put("schema.jsonld", ld_pretty)

    # page.md and meta.json
    md = parse_md(draft, canonical)
    title = " ".join(md.title.split()) or brief.get("title", "")
    description = md.meta.get("description") or brief.get("meta_description", "")
    h1 = md.h1 or brief.get("h1", "")
    front = "---\ntitle: %s\ndescription: %s\ncanonical: %s\n---\n\n" % (
        json.dumps(title, ensure_ascii=False),
        json.dumps(description, ensure_ascii=False),
        json.dumps(canonical, ensure_ascii=False),
    )
    put("page.md", front + "\n\n".join(b for b in md.blocks if b.strip()) + "\n")
    meta = {
        "slug": args.slug,
        "url_path": url_path,
        "canonical": canonical,
        "title": title,
        "description": description,
        "h1": h1,
        "og:title": md.meta.get("og:title") or title,
        "og:description": md.meta.get("og:description") or description,
        "og:url": canonical,
        "og:type": "website",
        "word_count": md.words,
    }
    put("meta.json", json.dumps(meta, indent=2, ensure_ascii=False) + "\n")

    # links.csv
    csv_path = os.path.join(out_dir, "links.csv")
    with open(csv_path, "w", encoding="utf-8", newline="") as fh:
        w = csv.writer(fh)
        w.writerow(["direction", "source", "target", "anchor", "sentence", "new_sentence"])
        for o in outgoing:
            w.writerow(["outgoing", url_path, o.get("target", ""), o.get("anchor", ""),
                        o.get("sentence", ""), ""])
        for i in incoming:
            w.writerow(["incoming", i.get("source_page", ""), i.get("target", url_path),
                        i.get("anchor", ""), i.get("sentence", ""), i.get("new_sentence", "")])
    written.append("links.csv")

    # llms-line.txt
    md_path = "/index.md" if url_path == "/" else url_path.rstrip("/") + ".md"
    put("llms-line.txt", "- [%s](%s%s): %s\n" % (title, domain, md_path, description))

    # reports
    put("CHECK-BEFORE-PUBLISHING.md", build_check_file(force_note, to_check, qa, research, incoming))
    put("qa-report.md", build_qa_report(out_dir, qa, force_note))

    for name in written:
        print(name)
    return 0


if __name__ == "__main__":
    sys.exit(main())
