#!/usr/bin/env python3
"""Internal link helper for seo-page-team.

Subcommands:
  pages    print the existing pages (path, title, h1, headings, words) as JSON
  suggest  write out/<slug>/links-candidates.json with outgoing and incoming
           link candidates for a new page

Python 3.9, standard library only. Never writes absolute paths into outputs.
"""

import argparse
import html
import json
import os
import re
import sys
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

CONFIG_NAME = "seo-team.config.json"

STOPWORDS = set(
    "a an the of in on at to for and or but with without from by is are was were "
    "be been how what why when where which who do does did can could should would "
    "will your our my you we it its this that these those as vs about into than "
    "then there here".split()
)

VOID_TAGS = {
    "br", "img", "hr", "input", "meta", "link", "area", "base", "col", "embed",
    "source", "track", "wbr", "param",
}
# Content inside these is not visible page text. nav/footer/aside are left out
# so that sentence suggestions come from the main content only.
SKIP_TAGS = {"script", "style", "noscript", "template", "svg", "head", "nav", "footer", "aside"}
HEADING_TAGS = {"h1", "h2", "h3", "h4", "h5", "h6"}
PARA_TAGS = {"p", "li", "td", "dd", "blockquote"}
BLOCK_TAGS = HEADING_TAGS | PARA_TAGS | {"th", "dt"}
FLUSH_ON_START = BLOCK_TAGS | {"ul", "ol", "div", "section", "article", "table", "tr", "main"}


# --------------------------------------------------------------------------
# HTML parsing
# --------------------------------------------------------------------------

class PageParser(HTMLParser):
    """Collects title, headings, paragraph blocks, links and a word count."""

    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.stack = []  # (tag, is_skip)
        self.skip = 0
        self.title = ""
        self.in_title = False
        self.h1 = None
        self.headings = []
        self.words = 0
        self.blocks = []  # paragraph-like blocks: dict(text, hrefs, link_texts)
        self.hrefs = []  # every href on the page, including nav and footer
        self.cur = None
        self.anchor = None

    # -- helpers
    def _flush(self):
        cur = self.cur
        self.cur = None
        self.anchor = None
        if cur is None:
            return
        text = " ".join("".join(cur["parts"]).split())
        if not text:
            return
        tag = cur["tag"]
        if tag in HEADING_TAGS:
            if tag == "h1" and self.h1 is None:
                self.h1 = text
            elif tag in ("h2", "h3"):
                self.headings.append(text)
        elif tag in PARA_TAGS:
            self.blocks.append({"text": text, "hrefs": cur["hrefs"], "link_texts": cur["link_texts"]})

    # -- parser callbacks
    def handle_starttag(self, tag, attrs):
        attrd = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "a" and attrd.get("href"):
            self.hrefs.append(attrd["href"])
        if tag in VOID_TAGS:
            if tag == "br" and self.cur is not None and self.skip == 0:
                self.cur["parts"].append(" ")
            return
        is_skip = tag in SKIP_TAGS or "hidden" in attrd
        if tag in FLUSH_ON_START:
            self._flush()
        self.stack.append((tag, is_skip))
        if is_skip:
            self.skip += 1
        if self.skip == 0:
            if tag in BLOCK_TAGS:
                self.cur = {"tag": tag, "parts": [], "hrefs": [], "link_texts": []}
            elif tag == "a" and attrd.get("href") and self.cur is not None:
                self.cur["hrefs"].append(attrd["href"])
                self.anchor = []

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if tag == "a" and self.anchor is not None and self.cur is not None:
            text = " ".join("".join(self.anchor).split())
            if text:
                self.cur["link_texts"].append(text)
            self.anchor = None
        if tag in BLOCK_TAGS or tag in FLUSH_ON_START:
            self._flush()
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                for _t, sk in self.stack[i:]:
                    if sk:
                        self.skip -= 1
                del self.stack[i:]
                break

    def handle_data(self, data):
        if self.in_title:
            self.title += data
            return
        if self.skip:
            return
        self.words += len(data.split())
        if self.cur is not None:
            self.cur["parts"].append(data)
            if self.anchor is not None:
                self.anchor.append(data)

    def close(self):
        HTMLParser.close(self)
        self._flush()


def parse_html(text):
    p = PageParser()
    p.feed(text)
    p.close()
    return p


# --------------------------------------------------------------------------
# Project files
# --------------------------------------------------------------------------

def die(msg, code=2):
    sys.stderr.write(msg + "\n")
    sys.exit(code)


def load_json(path, what):
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return json.load(fh)
    except FileNotFoundError:
        die("Missing %s" % what)
    except ValueError as exc:
        die("Cannot parse %s: %s" % (what, exc))


def load_config(project):
    cfg = load_json(os.path.join(project, CONFIG_NAME), CONFIG_NAME)
    cfg.setdefault("pages_dir", "site")
    cfg.setdefault("output_dir", "out")
    cfg.setdefault("domain", "")
    cfg.setdefault("site_name", "")
    return cfg


def path_for_file(rel):
    """site/index.html -> '/', site/a/index.html -> '/a/', site/a.html -> '/a/'."""
    rel = rel.replace(os.sep, "/")
    base = os.path.basename(rel)
    if base.lower() in ("index.html", "index.htm"):
        d = os.path.dirname(rel)
        return "/" + d + "/" if d else "/"
    stem = rel.rsplit(".", 1)[0]
    return "/" + stem + "/"


def read_text(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def scan_pages(project, cfg):
    """Return a list of page dicts (with internal parse data under '_p')."""
    root = os.path.join(project, cfg["pages_dir"])
    pages = []
    seen = set()
    if not os.path.isdir(root):
        return pages
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            if not name.lower().endswith((".html", ".htm")):
                continue
            full = os.path.join(dirpath, name)
            rel = os.path.relpath(full, root)
            path = path_for_file(rel)
            if path in seen:
                continue
            seen.add(path)
            p = parse_html(read_text(full))
            pages.append({
                "path": path,
                "title": " ".join(p.title.split()),
                "h1": p.h1 or "",
                "headings": p.headings,
                "words": p.words,
                "_p": p,
            })
    pages.sort(key=lambda x: x["path"])
    return pages


def public_page(page):
    return {k: page[k] for k in ("path", "title", "h1", "headings", "words")}


# --------------------------------------------------------------------------
# Phrase logic
# --------------------------------------------------------------------------

def tokens(text):
    return re.findall(r"[a-z0-9]+", text.lower().replace("'", ""))


def strip_edges(toks):
    toks = list(toks)
    while toks and toks[0] in STOPWORDS:
        toks.pop(0)
    while toks and toks[-1] in STOPWORDS:
        toks.pop()
    return toks


def title_head(title):
    """Title without the ' | Site name' or ' - Site name' suffix."""
    for sep in (" | ", " - "):
        if sep in title:
            return title.split(sep)[0]
    return title


def ngrams(toks, sizes=(2, 3)):
    out = []
    for n in sizes:
        for i in range(0, len(toks) - n + 1):
            g = strip_edges(toks[i:i + n])
            if len(g) >= 2:
                out.append(tuple(g))
    return out


def page_phrases(page, site_name):
    """dict: phrase tokens tuple -> True when it is the full H1 phrase."""
    phrases = {}
    if page["path"] == "/":
        t = tuple(tokens(site_name))
        if t:
            phrases[t] = False
        return phrases
    h1_toks = tuple(strip_edges(tokens(page["h1"])))

    site_toks = set(tokens(site_name))

    def add(t, full=False):
        t = tuple(t)
        if not t:
            return
        if len(t) == 1 and t[0] in site_toks:
            return  # a lone site-name word would match every sentence
        if len(t) == 1 and not (full and len(t[0]) >= 4):
            return
        phrases[t] = phrases.get(t, False) or full

    if h1_toks:
        add(h1_toks, True)
    head = tuple(strip_edges(tokens(title_head(page["title"]))))
    if head:
        add(head, head == h1_toks)
    for g in ngrams(tokens(page["h1"])):
        add(g)
    slug_toks = tokens(page["path"].replace("/", " ").replace("-", " "))
    slug_full = strip_edges(slug_toks)
    if len(slug_full) >= 2:
        add(slug_full)
    for g in ngrams(slug_toks):
        add(g)
    return phrases


def phrase_regex(toks):
    parts = [re.escape(t) + r"(?:s|es)?" for t in toks]
    return re.compile(r"(?<![A-Za-z0-9])" + r"[\s\-]+".join(parts) + r"(?![A-Za-z0-9])", re.I)


def find_phrase(sentence, regex, link_texts):
    """First match of regex in sentence that is not inside an existing link text."""
    lowered = [lt.lower() for lt in link_texts]
    for m in regex.finditer(sentence):
        txt = m.group(0).lower()
        if any(txt in lt for lt in lowered):
            continue
        return m
    return None


def split_sentences(text):
    parts = re.split(r"(?<=[.!?])\s+", text.strip())
    return [s.strip() for s in parts if s.strip()]


def normalize_href(href, domain, base_path):
    """Return the internal URL path an href points at, or None."""
    href = (href or "").strip()
    if not href or href.startswith(("mailto:", "tel:", "javascript:")):
        return None
    base = (domain.rstrip("/") or "https://site.invalid") + base_path
    full = urljoin(base, href)
    u = urlparse(full)
    want = urlparse(domain or "https://site.invalid").netloc.lower()
    if u.netloc.lower() != want:
        return None
    path = u.path or "/"
    if path.endswith("/index.html"):
        path = path[:-10]
    elif path.endswith(".html"):
        path = path[:-5] + "/"
    elif not path.endswith("/"):
        path += "/"
    return path


def block_targets(block, domain, base_path):
    out = set()
    for h in block["hrefs"]:
        n = normalize_href(h, domain, base_path)
        if n:
            out.add(n)
    return out


def page_targets(parser, domain, base_path):
    out = set()
    for h in parser.hrefs:
        n = normalize_href(h, domain, base_path)
        if n:
            out.add(n)
    return out


# --------------------------------------------------------------------------
# Subcommands
# --------------------------------------------------------------------------

def cmd_pages(args):
    cfg = load_config(args.project)
    pages = scan_pages(args.project, cfg)
    print(json.dumps([public_page(p) for p in pages], indent=2, ensure_ascii=False))
    return 0


def brief_sentences(brief):
    """Fallback sentence source when there is no draft."""
    out = []
    for sec in brief.get("sections", []) or []:
        if sec.get("heading"):
            out.append(sec["heading"])
        if sec.get("answer_requirement"):
            out.extend(split_sentences(sec["answer_requirement"]))
    return out


def outgoing_candidates(brief, draft_text, pages, cfg):
    domain = cfg["domain"]
    new_path = brief.get("url_path", "")
    compiled = []
    for pg in pages:
        if pg["path"] == new_path:
            continue
        phr = page_phrases(pg, cfg["site_name"])
        compiled.append((pg, [(t, full, phrase_regex(t)) for t, full in phr.items()]))

    units = []  # (sentence, targets already linked, link_texts)
    from_brief = draft_text is None
    if from_brief:
        for s in brief_sentences(brief):
            units.append((s, set(), []))
    else:
        dp = parse_html(draft_text)
        for blk in dp.blocks:
            tg = block_targets(blk, domain, new_path)
            for s in split_sentences(blk["text"]):
                units.append((s, tg, blk["link_texts"]))

    best = {}
    for sentence, linked, link_texts in units:
        for pg, plist in compiled:
            if pg["path"] in linked:
                continue
            top = None
            for toks, full, rx in plist:
                m = find_phrase(sentence, rx, link_texts)
                if not m:
                    continue
                score = len(toks) + (1 if full else 0)
                if top is None or score > top[0]:
                    top = (score, m.group(0), full)
            if top is None:
                continue
            cur = best.get(pg["path"])
            if cur is None or top[0] > cur["score"]:
                if top[2]:
                    why = 'Sentence mentions "%s", the full H1 of this page.' % top[1]
                elif pg["path"] == "/":
                    why = 'Sentence names the site, "%s".' % top[1]
                else:
                    why = 'Sentence mentions "%s", a topic phrase from this page\'s H1, title or URL.' % top[1]
                item = {
                    "target": pg["path"],
                    "target_title": pg["title"],
                    "anchor": top[1],
                    "sentence": sentence,
                    "score": top[0],
                    "reason": why,
                }
                if from_brief:
                    item["from_brief"] = True
                best[pg["path"]] = item
    ranked = sorted(best.values(), key=lambda x: (-x["score"], x["target"]))
    return ranked[:10]


def target_phrases(brief):
    """lowercase phrase -> (tokens, kind, bonus) for the new page."""
    found = {}

    def add(text, kind, bonus):
        toks = tuple(tokens(text or ""))
        if not toks:
            return
        key = " ".join(toks)
        if key not in found or bonus > found[key][2]:
            found[key] = (toks, kind, bonus)

    add(brief.get("primary_query"), "primary query", 1)
    add(brief.get("h1"), "H1", 1)
    for sec in brief.get("sections", []) or []:
        add(sec.get("target_query"), "section target query", 0)
    for ent in brief.get("entities", []) or []:
        name = ent.get("name") if isinstance(ent, dict) else ent
        add(name, "entity", 0)
    return list(found.values())


def incoming_candidates(brief, pages, cfg):
    domain = cfg["domain"]
    new_path = brief.get("url_path", "")
    phrases = [(toks, kind, bonus, phrase_regex(toks)) for toks, kind, bonus in target_phrases(brief)]
    results = {}
    already = []
    for pg in pages:
        if pg["path"] == new_path:
            continue
        parser = pg["_p"]
        links_here = new_path in page_targets(parser, domain, pg["path"])
        best = None
        for blk in parser.blocks:
            if new_path in block_targets(blk, domain, pg["path"]):
                continue
            for sentence in split_sentences(blk["text"]):
                for toks, kind, bonus, rx in phrases:
                    m = find_phrase(sentence, rx, blk["link_texts"])
                    if not m:
                        continue
                    score = len(toks) + bonus
                    if best is None or score > best["score"]:
                        a = m.group(0)
                        new_sentence = (
                            html.escape(sentence[:m.start()], quote=False)
                            + '<a href="%s">%s</a>' % (new_path, html.escape(a, quote=False))
                            + html.escape(sentence[m.end():], quote=False)
                        )
                        best = {
                            "source_page": pg["path"],
                            "source_title": pg["title"],
                            "anchor": a,
                            "sentence": sentence,
                            "new_sentence": new_sentence,
                            "score": score,
                            "reason": 'Sentence mentions "%s", the %s of the new page.' % (a, kind),
                            "already_links": links_here,
                        }
        if links_here:
            already.append(pg["path"])
        elif best is not None:
            results[pg["path"]] = best
    ranked = sorted(results.values(), key=lambda x: (-x["score"], x["source_page"]))
    return ranked, sorted(already)


def cmd_suggest(args):
    cfg = load_config(args.project)
    out_dir = os.path.join(args.project, cfg["output_dir"], args.slug)
    brief = load_json(os.path.join(out_dir, "brief.json"), "brief.json for slug %s" % args.slug)
    if not brief.get("url_path"):
        die("brief.json has no url_path")
    draft_path = os.path.join(out_dir, "draft.html")
    draft_text = read_text(draft_path) if os.path.isfile(draft_path) else None
    pages = scan_pages(args.project, cfg)

    outgoing = outgoing_candidates(brief, draft_text, pages, cfg)
    incoming, already = incoming_candidates(brief, pages, cfg)
    result = {
        "page": brief["url_path"],
        "outgoing": outgoing,
        "incoming": incoming,
        "already_linking": already,
    }
    out_path = os.path.join(out_dir, "links-candidates.json")
    with open(out_path, "w", encoding="utf-8") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    rel = "/".join([cfg["output_dir"], args.slug, "links-candidates.json"])
    print("Scanned %d existing pages." % len(pages))
    if draft_text is None:
        print("No draft.html yet: outgoing suggestions come from the brief only.")
    print("Outgoing candidates: %d" % len(outgoing))
    for o in outgoing[:5]:
        print('  %s  <- "%s" (score %d)' % (o["target"], o["anchor"], o["score"]))
    print("Incoming candidates: %d" % len(incoming))
    for i in incoming[:5]:
        print('  %s  -> "%s" (score %d)' % (i["source_page"], i["anchor"], i["score"]))
    print("Pages already linking to %s: %d" % (brief["url_path"], len(already)))
    print("Wrote %s" % rel)
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description="Internal link helper for seo-page-team.")
    sub = ap.add_subparsers(dest="cmd")
    sub.required = True
    p1 = sub.add_parser("pages", help="list existing pages as JSON")
    p1.add_argument("--project", required=True)
    p1.set_defaults(func=cmd_pages)
    p2 = sub.add_parser("suggest", help="write links-candidates.json for a slug")
    p2.add_argument("--project", required=True)
    p2.add_argument("--slug", required=True)
    p2.set_defaults(func=cmd_suggest)
    args = ap.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
