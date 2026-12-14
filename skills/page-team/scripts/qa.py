#!/usr/bin/env python3
"""Deterministic QA gate for seo-page-team.

Usage:
    python3 qa.py --project <folder with seo-team.config.json> --slug <slug> [--round N]

Reads <project>/<output_dir>/<slug>/{brief.json, draft.html, schema.json,
links.json, to-check.json} plus the facts file and pages_dir named in the
config. Writes qa.json (and qa-round-N.json when --round is given) in the same
folder. Exit codes: 0 pass, 1 fail, 2 usage or input error.

Python 3.9, standard library only. The file contracts live in
skills/page-team/references/contracts.md.
"""
import argparse
import io
import json
import os
import re
import sys
from collections import namedtuple
from html.parser import HTMLParser
from urllib.parse import unquote

EM_DASH = "\u2014"


class InputError(Exception):
    """A missing or unreadable input file. Maps to exit code 2."""


# ---------------------------------------------------------------------------
# Text normalisation and tokens
# ---------------------------------------------------------------------------

QUOTE_MAP = {
    "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'", "\u2032": "'",
    "\u201c": '"', "\u201d": '"', "\u201e": '"', "\u2033": '"',
    "\u00a0": " ",
}


def normalize(text):
    """Lowercase, straighten quotes, collapse whitespace."""
    if text is None:
        return ""
    for old, new in QUOTE_MAP.items():
        text = text.replace(old, new)
    return re.sub(r"\s+", " ", text).strip().lower()


def norm_phrase(text):
    """normalize() plus trailing punctuation removed, for comparing phrases."""
    return re.sub(r"[\s.,;:!?\"')\]]+$", "", normalize(text))


def contains_phrase(norm_text, phrase):
    """Whole-word match of a phrase in already normalized text.

    A trailing plural (s or es) on the phrase is accepted.
    """
    p = normalize(phrase)
    if not p:
        return True
    pattern = r"(?<![a-z0-9])" + re.escape(p) + r"(?:s|es)?(?![a-z0-9])"
    return re.search(pattern, norm_text) is not None


def clean_out(text):
    """Keep em dashes out of anything the script prints or writes."""
    return str(text).replace(EM_DASH, "-")


STOPWORDS = set("""
a about after all also am an and any are as at be been being but by can could
did do does doing done don doesn isn aren didn won for from get got had has
have how i if in into is it its just let me more most much many my no not of on
or our out over per s so some such t than that the their them then there these
they this those to too up us very was we were what when where which who why will
with would yes you your
""".split())


def stem_word(w):
    """Light stemming: strip s, es, ing, ed when the word is longer than 4."""
    if len(w) > 4:
        for suffix in ("ing", "ed", "es", "s"):
            if w.endswith(suffix):
                if suffix == "s" and w.endswith("ss"):
                    break
                if len(w) - len(suffix) >= 3:
                    w = w[:-len(suffix)]
                break
    if len(w) >= 4 and w.endswith("e"):
        w = w[:-1]
    return w


def token_pairs(text, drop_stop=True):
    """List of (stem, original word), unique by stem, in order."""
    seen = set()
    out = []
    for w in re.findall(r"[a-z0-9]+", normalize(text)):
        if drop_stop and (w in STOPWORDS or len(w) < 2):
            continue
        s = stem_word(w)
        if s in seen:
            continue
        seen.add(s)
        out.append((s, w))
    return out


def stem_set(text):
    return set(s for s, _ in token_pairs(text))


def token_coverage(query, text):
    """Return (found_words, missing_words) of the query's content tokens in text."""
    have = stem_set(text)
    found = []
    missing = []
    for stem, word in token_pairs(query):
        (found if stem in have else missing).append(word)
    return found, missing


# ---------------------------------------------------------------------------
# HTML parsing into a small tree
# ---------------------------------------------------------------------------

VOID = set("area base br col embed hr img input link meta param source track wbr".split())
SKIP_TAGS = set(["script", "style", "noscript", "template", "head", "title"])
INLINE = set("""a abbr b bdi bdo cite code data dfn em i kbd mark q s samp small
span strong sub sup time u var""".split())
HEADINGS = set(["h1", "h2", "h3", "h4", "h5", "h6"])
LEAF_BLOCKS = set(["li", "td", "th", "dt", "dd", "figcaption", "caption",
                   "summary", "label", "button"])
CLOSES_P = set("""address article aside blockquote div dl fieldset figure footer
form h1 h2 h3 h4 h5 h6 header hr main nav ol p pre section table ul""".split())


class Node(object):
    __slots__ = ("tag", "attrs", "children", "parent")

    def __init__(self, tag, attrs=None, parent=None):
        self.tag = tag
        self.attrs = attrs or {}
        self.children = []
        self.parent = parent


class _Builder(HTMLParser):
    def __init__(self):
        HTMLParser.__init__(self, convert_charrefs=True)
        self.root = Node("#root")
        self.stack = [self.root]

    def _open(self, tag, attrs, push):
        tag = tag.lower()
        top = self.stack[-1]
        if top.tag == "p" and tag in CLOSES_P:
            self.stack.pop()
        elif top.tag == "li" and tag == "li":
            self.stack.pop()
        node = Node(tag, dict((k.lower(), v if v is not None else "") for k, v in attrs),
                    self.stack[-1])
        self.stack[-1].children.append(node)
        if push and tag not in VOID:
            self.stack.append(node)

    def handle_starttag(self, tag, attrs):
        self._open(tag, attrs, True)

    def handle_startendtag(self, tag, attrs):
        self._open(tag, attrs, False)

    def handle_endtag(self, tag):
        tag = tag.lower()
        if tag in VOID:
            return
        for i in range(len(self.stack) - 1, 0, -1):
            if self.stack[i].tag == tag:
                del self.stack[i:]
                return

    def handle_data(self, data):
        kids = self.stack[-1].children
        if kids and isinstance(kids[-1], str):
            kids[-1] += data
        else:
            kids.append(data)


def is_hidden(node):
    if "hidden" in node.attrs:
        return True
    return node.attrs.get("aria-hidden", "").strip().lower() == "true"


def _collect(node, parts):
    for ch in node.children:
        if isinstance(ch, str):
            parts.append(ch)
            continue
        if ch.tag in SKIP_TAGS or is_hidden(ch):
            continue
        blockish = ch.tag not in INLINE
        if blockish or ch.tag == "br":
            parts.append(" ")
        _collect(ch, parts)
        if blockish:
            parts.append(" ")


def text_of(node):
    parts = []
    _collect(node, parts)
    return re.sub(r"\s+", " ", "".join(parts)).strip()


def iter_elements(node, skip=("script", "style", "template")):
    for ch in node.children:
        if isinstance(ch, Node):
            if ch.tag in skip:
                continue
            yield ch
            for sub in iter_elements(ch, skip):
                yield sub


def next_element(node):
    """The next sibling element, skipping whitespace and hidden elements."""
    parent = node.parent
    if parent is None:
        return None
    sibs = parent.children
    idx = 0
    for i, s in enumerate(sibs):
        if s is node:
            idx = i
            break
    for s in sibs[idx + 1:]:
        if isinstance(s, str):
            if s.strip():
                return Node("#text")
            continue
        if s.tag in SKIP_TAGS or is_hidden(s):
            continue
        return s
    return None


Chunk = namedtuple("Chunk", "kind level text node")


def build_chunks(node, out):
    """Visible content in document order: headings (h), paragraphs (p), other text (t)."""
    for ch in node.children:
        if isinstance(ch, str):
            t = re.sub(r"\s+", " ", ch).strip()
            if t:
                out.append(Chunk("t", 0, t, None))
            continue
        if ch.tag in SKIP_TAGS or is_hidden(ch):
            continue
        if ch.tag in HEADINGS:
            out.append(Chunk("h", int(ch.tag[1]), text_of(ch), ch))
        elif ch.tag == "p":
            out.append(Chunk("p", 0, text_of(ch), ch))
        elif ch.tag in LEAF_BLOCKS:
            out.append(Chunk("t", 0, text_of(ch), ch))
        else:
            build_chunks(ch, out)


class Page(object):
    def __init__(self, html):
        builder = _Builder()
        builder.feed(html)
        builder.close()
        self.root = builder.root
        self.title = None
        self.meta = None
        body = None
        for el in iter_elements(self.root):
            if el.tag == "title" and self.title is None:
                self.title = re.sub(
                    r"\s+", " ", "".join(c for c in el.children if isinstance(c, str))).strip()
            elif el.tag == "meta" and self.meta is None:
                if el.attrs.get("name", "").strip().lower() == "description":
                    self.meta = re.sub(r"\s+", " ", el.attrs.get("content", "")).strip()
            elif el.tag == "body" and body is None:
                body = el
        self.body = body if body is not None else self.root
        self.chunks = []
        build_chunks(self.body, self.chunks)
        self.text = text_of(self.body)
        self.norm_text = normalize(self.text)

    def elements(self, tag):
        return [e for e in iter_elements(self.body) if e.tag == tag]

    def h1_texts(self):
        return [c.text for c in self.chunks if c.kind == "h" and c.level == 1]

    def find_headings(self, text, levels=(2, 3)):
        want = norm_phrase(text)
        return [i for i, c in enumerate(self.chunks)
                if c.kind == "h" and c.level in levels and norm_phrase(c.text) == want]

    def section(self, idx, stop_all=False):
        """Chunks after heading idx up to the next heading (same or higher level)."""
        level = self.chunks[idx].level
        out = []
        for c in self.chunks[idx + 1:]:
            if c.kind == "h" and (stop_all or c.level <= level):
                break
            out.append(c)
        return out

    def section_text(self, idx, stop_all=False):
        return " ".join(c.text for c in self.section(idx, stop_all))


def visible_text(html):
    """Visible text of an HTML document (see module rules)."""
    return Page(html).text


# ---------------------------------------------------------------------------
# Number claims (facts lock)
# ---------------------------------------------------------------------------

_NUM = r"\d+(?:,\d{3})*(?:\.\d+)?"
_UNITS = r"minutes?|hours?|days?|weeks?|months?|years?|miles?|km"
CLAIM_RE = re.compile(
    r"(?P<cur>[\u00a3$\u20ac]\s?(?P<curv>%s))"
    r"|(?P<pct>(?P<pctv>%s)\s?(?:%%|percent\b))"
    r"|(?P<unit>(?P<unitv>%s)[\s-]*(?P<unitu>%s)\b)"
    r"|(?P<num>%s)" % (_NUM, _NUM, _NUM, _UNITS, _NUM),
    re.IGNORECASE)


def norm_number(s):
    """Remove commas and trailing zero decimals: '1,200.00' -> '1200'."""
    s = s.replace(",", "")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s


def singular_unit(u):
    u = u.lower()
    return u[:-1] if u.endswith("s") else u


def _digit_count(s):
    return len(re.sub(r"\D", "", s))


def extract_claims(text):
    """Number claims in page text.

    Returns dicts with kind (currency, percent, unit, number), key, raw, start.
    Single digit numbers are only claims when they carry a unit.
    """
    out = []
    for m in CLAIM_RE.finditer(text):
        if m.group("cur"):
            out.append({"kind": "currency", "key": norm_number(m.group("curv")),
                        "raw": m.group("cur"), "start": m.start()})
        elif m.group("pct"):
            out.append({"kind": "percent", "key": norm_number(m.group("pctv")) + "%",
                        "raw": m.group("pct"), "start": m.start()})
        elif m.group("unit"):
            out.append({"kind": "unit",
                        "key": norm_number(m.group("unitv")) + " " + singular_unit(m.group("unitu")),
                        "raw": m.group("unit"), "start": m.start()})
        elif m.group("num"):
            if _digit_count(m.group("num")) >= 2:
                out.append({"kind": "number", "key": norm_number(m.group("num")),
                            "raw": m.group("num"), "start": m.start()})
    return out


def facts_sets(text):
    """Return (numbers, percents, units) sets found in the facts file."""
    nums, pcts, units = set(), set(), set()
    for m in CLAIM_RE.finditer(text):
        if m.group("cur"):
            nums.add(norm_number(m.group("curv")))
        elif m.group("pct"):
            v = norm_number(m.group("pctv"))
            nums.add(v)
            pcts.add(v + "%")
        elif m.group("unit"):
            v = norm_number(m.group("unitv"))
            nums.add(v)
            units.add(v + " " + singular_unit(m.group("unitu")))
        elif m.group("num"):
            nums.add(norm_number(m.group("num")))
    return nums, pcts, units


def context_words(text, start, before=4, after=4):
    words = [(m.start(), m.group(0)) for m in re.finditer(r"\S+", text)]
    idx = 0
    for i, (pos, w) in enumerate(words):
        if pos <= start < pos + len(w):
            idx = i
            break
    lo = max(0, idx - before)
    return " ".join(w for _, w in words[lo:idx + after + 1])


# ---------------------------------------------------------------------------
# Paths and links
# ---------------------------------------------------------------------------

def norm_path(p):
    """Normalise a URL path: no query or fragment, .html dropped, trailing slash.

    Paths whose last segment has another extension (assets) keep no slash.
    """
    p = p.split("#", 1)[0].split("?", 1)[0]
    p = unquote(p).strip()
    if not p.startswith("/"):
        p = "/" + p
    p = re.sub(r"/{2,}", "/", p)
    low = p.lower()
    if low.endswith("/index.html") or low.endswith("/index.htm"):
        p = p[:p.rfind("/") + 1]
    elif low.endswith(".html"):
        p = p[:-5]
    elif low.endswith(".htm"):
        p = p[:-4]
    if "." in p.rsplit("/", 1)[-1]:
        return p
    if not p.endswith("/"):
        p += "/"
    return p


def path_for_file(rel):
    """URL path for a file path relative to pages_dir."""
    return norm_path("/" + rel.replace(os.sep, "/"))


def build_pages(pages_dir):
    """Map URL path -> file path relative to pages_dir."""
    pages = {}
    for root, dirs, files in os.walk(pages_dir):
        dirs.sort()
        for name in sorted(files):
            if name.lower().endswith((".html", ".htm")):
                rel = os.path.relpath(os.path.join(root, name), pages_dir)
                pages.setdefault(path_for_file(rel), rel.replace(os.sep, "/"))
    return pages


def href_to_path(href, domain):
    """Internal path for an href, or None when the link is external or not root-relative."""
    h = (href or "").strip()
    if not h or h.lower().startswith(("#", "mailto:", "tel:", "javascript:", "data:", "sms:")):
        return None
    d = (domain or "").strip().rstrip("/")
    if d:
        dn = re.sub(r"^https?://", "", d, flags=re.IGNORECASE).lower()
        m = re.match(r"^(?:https?:)?//" + re.escape(dn) + r"(?=[/?#]|$)(.*)$", h, re.IGNORECASE)
        if m:
            return norm_path(m.group(1) or "/")
    if h.startswith("/") and not h.startswith("//"):
        return norm_path(h)
    return None


# ---------------------------------------------------------------------------
# Schema helpers
# ---------------------------------------------------------------------------

def collect_nodes(data):
    """Every dict with an @type, at any depth, in document order."""
    out = []

    def walk(x):
        if isinstance(x, dict):
            if "@type" in x:
                out.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(data)
    return out


def get_types(node):
    t = node.get("@type")
    if isinstance(t, str):
        return [t]
    if isinstance(t, list):
        return [x for x in t if isinstance(x, str)]
    return []


def is_empty(v):
    if v is None:
        return True
    if isinstance(v, str) and not v.strip():
        return True
    if isinstance(v, (list, dict)) and not v:
        return True
    return False


def as_strings(v):
    if isinstance(v, bool):
        return []
    if isinstance(v, str):
        return [v]
    if isinstance(v, (int, float)):
        return [str(v)]
    if isinstance(v, list):
        out = []
        for x in v:
            out.extend(as_strings(x))
        return out
    return []


def required_props(types):
    """List of (type, [required props]) for the node's types."""
    out = []
    for t in types:
        if t == "Service":
            out.append((t, ["name", "provider"]))
        elif t in ("Organization", "LocalBusiness") or t.endswith("Business") or t.endswith("Store"):
            out.append((t, ["name", "url"]))
        elif t == "Product":
            out.append((t, ["name"]))
        elif t == "Offer":
            out.append((t, ["price", "priceCurrency"]))
        elif t == "FAQPage":
            out.append((t, ["mainEntity"]))
        elif t == "Question":
            out.append((t, ["name", "acceptedAnswer"]))
        elif t == "Answer":
            out.append((t, ["text"]))
        elif t == "BreadcrumbList":
            out.append((t, ["itemListElement"]))
        elif t in ("Article", "BlogPosting"):
            out.append((t, ["headline"]))
        elif t == "PostalAddress":
            out.append((t, ["addressLocality"]))
    return out


def node_label(node, t):
    name = node.get("name")
    if isinstance(name, str) and name.strip():
        return "%s '%s'" % (t, name.strip()[:40])
    return t


# ---------------------------------------------------------------------------
# Context
# ---------------------------------------------------------------------------

BUILTIN_BANNED = ["game-changer", "game changer", "delve", "in today's fast-paced",
                  "unlock the power", "seamless", "elevate your", "look no further",
                  "it's important to note", "not just"]

FILLER_OPENERS = ["in today's", "when it comes to", "let's", "have you ever", "are you",
                  "if you're looking", "in this section", "before we", "it's no secret",
                  "imagine", "look no further", "welcome to", "whether you"]

ORPHAN_RE = re.compile(r"(?:it|this|they|these|that|those)(?:\s|')")


class Ctx(object):
    pass


def read_json(path, label):
    if not os.path.isfile(path):
        raise InputError("missing file: %s" % label)
    try:
        with io.open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except ValueError as e:
        raise InputError("bad JSON in %s: %s" % (label, e))


def read_text(path, label):
    if not os.path.isfile(path):
        raise InputError("missing file: %s" % label)
    with io.open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read()


def build_ctx(project, slug):
    if not os.path.isdir(project):
        raise InputError("--project is not a folder")
    if not slug or "/" in slug or "\\" in slug or slug in (".", ".."):
        raise InputError("--slug must be a plain folder name")
    cfg_name = "seo-team.config.json"
    config = read_json(os.path.join(project, cfg_name), cfg_name)
    if not isinstance(config, dict):
        raise InputError("%s must be a JSON object" % cfg_name)
    c = Ctx()
    c.project = project
    c.config = config
    c.slug = slug
    c.domain = config.get("domain") or ""
    c.output_dir = config.get("output_dir") or "out"
    c.out_path = os.path.join(project, c.output_dir, slug)
    c.out_rel = c.output_dir + "/" + slug
    if not os.path.isdir(c.out_path):
        raise InputError("missing folder: %s" % c.out_rel)

    def rel(name):
        return c.out_rel + "/" + name

    brief_name = "brief.json"
    c.brief = read_json(os.path.join(c.out_path, brief_name), rel(brief_name))
    if not isinstance(c.brief, dict):
        raise InputError("%s must be a JSON object" % rel(brief_name))
    if not isinstance(c.brief.get("primary_query"), str) or not c.brief["primary_query"].strip():
        raise InputError("%s has no primary_query" % rel(brief_name))
    c.page = Page(read_text(os.path.join(c.out_path, "draft.html"), rel("draft.html")))

    schema_path = os.path.join(c.out_path, "schema.json")
    if not os.path.isfile(schema_path):
        raise InputError("missing file: %s" % rel("schema.json"))
    c.schema = None
    c.schema_error = None
    try:
        with io.open(schema_path, "r", encoding="utf-8") as f:
            c.schema = json.load(f)
    except ValueError as e:
        c.schema_error = str(e)
    c.nodes = collect_nodes(c.schema) if c.schema_error is None else []

    c.links = read_json(os.path.join(c.out_path, "links.json"), rel("links.json"))
    if not isinstance(c.links, dict):
        raise InputError("%s must be a JSON object" % rel("links.json"))

    c.to_check = None
    c.to_check_state = "missing"
    tc_path = os.path.join(c.out_path, "to-check.json")
    if os.path.isfile(tc_path):
        try:
            with io.open(tc_path, "r", encoding="utf-8") as f:
                c.to_check = json.load(f)
            c.to_check_state = "list" if isinstance(c.to_check, list) else "notlist"
        except ValueError:
            c.to_check_state = "badjson"

    facts_name = config.get("facts_file") or "brand-facts.md"
    c.facts = read_text(os.path.join(project, facts_name), facts_name)
    pages_name = config.get("pages_dir") or "site"
    pages_path = os.path.join(project, pages_name)
    if not os.path.isdir(pages_path):
        raise InputError("missing folder: %s" % pages_name)
    c.pages_path = pages_path
    c.pages = build_pages(pages_path)
    c.page_cache = {}
    return c


def source_page(c, path):
    """Parsed Page for an existing site page by URL path, or None."""
    if path not in c.pages:
        return None
    if path not in c.page_cache:
        html = read_text(os.path.join(c.pages_path, c.pages[path]), c.pages[path])
        c.page_cache[path] = Page(html)
    return c.page_cache[path]


def brief_sections(c):
    secs = c.brief.get("sections") or []
    return [s for s in secs if isinstance(s, dict)]


def brief_section_for(c, heading_text):
    want = norm_phrase(heading_text)
    for s in brief_sections(c):
        if norm_phrase(s.get("heading") or "") == want:
            return s
    return None


# ---------------------------------------------------------------------------
# Checks. Each returns (problems, ok_detail). A problem is
# (status, where, detail, fix). ok_detail None means: skip the check entirely.
# ---------------------------------------------------------------------------

def check_title_length(c):
    t = c.page.title
    if t is None or not t:
        return [("fail", "title", "The page has no <title>.",
                 "Add a title of 30 to 60 characters that contains the primary query.")], None
    n = len(t)
    if n < 30 or n > 60:
        return [("fail", "title", "Title is %d characters (allowed 30 to 60)." % n,
                 "Rewrite the title to 30 to 60 characters and keep the primary query in it.")], None
    return [], "Title is %d characters." % n


def check_meta_length(c):
    m = c.page.meta
    if m is None or not m:
        return [("fail", "meta description", "The page has no meta description.",
                 "Add a meta description of 120 to 158 characters.")], None
    n = len(m)
    if n < 120 or n > 158:
        return [("fail", "meta description",
                 "Meta description is %d characters (allowed 120 to 158)." % n,
                 "Rewrite the meta description to 120 to 158 characters.")], None
    return [], "Meta description is %d characters." % n


def check_one_h1(c):
    n = len(c.page.h1_texts())
    if n != 1:
        return [("fail", "h1", "Found %d h1 elements, expected exactly 1." % n,
                 "Keep one h1 and turn the others into h2 or remove them.")], None
    return [], "Exactly one h1."


def check_primary_query_placement(c):
    q = c.brief["primary_query"]
    stems = [s for s, _ in token_pairs(q)] or [s for s, _ in token_pairs(q, drop_stop=False)]
    problems = []

    def missing_in(text):
        have = stem_set(text)
        have |= set(s for s, _ in token_pairs(text, drop_stop=False))
        return [s for s in stems if s not in have]

    title = c.page.title or ""
    h1 = " ".join(c.page.h1_texts())
    meta = c.page.meta or ""
    if missing_in(title):
        problems.append(("fail", "title", "Primary query '%s' is not in the title." % q,
                         "Put the primary query words in the title, near the start."))
    if missing_in(h1):
        problems.append(("fail", "h1", "Primary query '%s' is not in the h1." % q,
                         "Put the primary query words in the h1."))
    if missing_in(meta):
        problems.append(("warn", "meta description",
                         "Primary query '%s' is not in the meta description." % q,
                         "Work the primary query into the meta description."))
    return problems, "Primary query '%s' is in the title, h1 and meta description." % q


def check_brief_headings(c):
    problems = []
    secs = brief_sections(c)
    for s in secs:
        h = s.get("heading") or ""
        if not c.page.find_headings(h):
            problems.append(("fail", "brief section: %s" % h,
                             "No h2 or h3 in the draft has this exact heading text.",
                             "Use the brief heading word for word as an h2 or h3."))
    return problems, "All %d brief headings are in the draft." % len(secs)


def check_query_in_heading(c):
    problems = []
    n = 0
    for s in brief_sections(c):
        tq = s.get("target_query")
        if not isinstance(tq, str) or not tq.strip():
            continue
        h = s.get("heading") or ""
        pairs = token_pairs(tq)
        if not pairs:
            continue
        n += 1
        found, missing = token_coverage(tq, h)
        if 3 * len(found) < 2 * len(pairs):
            problems.append(("fail", "heading: %s" % h,
                             "Heading covers %d of %d words of the target query '%s'. Missing: %s."
                             % (len(found), len(pairs), tq, ", ".join(missing)),
                             "Reword the heading so it carries at least two thirds of the target query words."))
    return problems, "Every section heading covers its target query (%d checked)." % n


def _lead_words(c, idx):
    texts = []
    for ch in c.page.chunks[idx + 1:]:
        if ch.kind == "h":
            break
        texts.append(ch.text)
    return " ".join(" ".join(texts).split()[:60])


def check_answer_first(c):
    problems = []
    chunks = c.page.chunks
    n = 0
    for i, ch in enumerate(chunks):
        if ch.kind != "h" or ch.level != 2:
            continue
        where = "h2: %s" % ch.text
        if "question" in normalize(ch.text):
            for j in range(i + 1, len(chunks)):
                d = chunks[j]
                if d.kind == "h" and d.level <= 2:
                    break
                if d.kind == "h" and d.level == 3:
                    n += 1
                    nx = next_element(d.node)
                    if nx is None or nx.tag != "p":
                        problems.append(("fail", "h3: %s" % d.text,
                                         "The element after this FAQ question is not a paragraph.",
                                         "Put one <p> with the answer directly after the h3."))
            continue
        n += 1
        nx = next_element(ch.node)
        if nx is None:
            problems.append(("fail", where, "Nothing follows this heading.",
                             "Add a paragraph that answers the heading directly."))
            continue
        if nx.tag != "p":
            problems.append(("fail", where,
                             "The first element after the heading is <%s>, not a paragraph." % nx.tag.lstrip("#"),
                             "Make the first element after the h2 a <p> that answers the heading."))
            continue
        ptext = text_of(nx)
        ntext = normalize(ptext)
        for f in FILLER_OPENERS:
            if re.match(re.escape(f) + r"(?![a-z0-9])", ntext):
                problems.append(("fail", where,
                                 "First paragraph starts with a filler opener: '%s'" % f,
                                 "Open with the direct answer, for example the price, the time or the yes or no."))
                break
        first = re.split(r"(?<=[.!?])\s+", ptext.strip(), maxsplit=1)[0]
        words = len(first.split())
        if words > 30:
            problems.append(("warn", where,
                             "First sentence is %d words (aim for 30 or fewer)." % words,
                             "Split the first sentence so the answer comes in under 30 words."))
        sec = brief_section_for(c, ch.text)
        if sec is not None:
            tq = sec.get("target_query")
            if isinstance(tq, str) and token_pairs(tq):
                have = stem_set(_lead_words(c, i))
                if not any(s in have for s, _ in token_pairs(tq)):
                    problems.append(("fail", where,
                                     "None of the target query words (%s) appear in the first 60 words of the section."
                                     % ", ".join(w for _, w in token_pairs(tq)),
                                     "Use at least one target query word in the opening answer."))
    return problems, "Every h2 and FAQ h3 opens with a paragraph that answers it (%d checked)." % n


def check_orphan_opener(c):
    problems = []
    chunks = c.page.chunks
    n = 0
    for i, ch in enumerate(chunks):
        if ch.kind != "h" or ch.level not in (2, 3):
            continue
        for d in chunks[i + 1:]:
            if d.kind == "h":
                break
            if d.kind == "p":
                n += 1
                if ORPHAN_RE.match(normalize(d.text) + " "):
                    problems.append(("fail", "%s: %s" % ("h%d" % ch.level, ch.text),
                                     "First paragraph starts with '%s', which points back to the heading."
                                     % d.text.split()[0],
                                     "Name the subject in the first words instead of It, This, They, These, That or Those."))
                break
    return problems, "No section opens with a pointing word (%d checked)." % n


def check_entity_coverage(c):
    problems = []
    page = c.page
    heading_texts = [normalize(ch.text) for ch in page.chunks
                     if ch.kind == "h" and ch.level in (2, 3)]
    missing_names = set()
    count = 0
    for e in c.brief.get("entities") or []:
        if isinstance(e, dict):
            name = str(e.get("name") or "")
            placement = e.get("placement") or "body"
        else:
            name, placement = str(e), "body"
        if not name:
            continue
        count += 1
        if not contains_phrase(page.norm_text, name):
            missing_names.add(normalize(name))
            problems.append(("fail", "entity: %s" % name,
                             "The entity is not in the visible text.",
                             "Work the entity into the page where it fits the topic."))
        elif placement == "heading" and not any(contains_phrase(h, name) for h in heading_texts):
            problems.append(("fail", "entity: %s" % name,
                             "The brief wants this entity in an h2 or h3 heading, but no heading has it.",
                             "Put the entity in a heading, or ask the strategist to change the placement."))
    for s in brief_sections(c):
        names = s.get("entities") or []
        if not names:
            continue
        idxs = page.find_headings(s.get("heading") or "")
        if not idxs:
            continue
        sec_norm = normalize(page.section_text(idxs[0]))
        for ent in names:
            name = str(ent.get("name") if isinstance(ent, dict) else ent)
            count += 1
            if contains_phrase(sec_norm, name):
                continue
            if contains_phrase(page.norm_text, name):
                problems.append(("warn", "section: %s" % s.get("heading"),
                                 "Entity '%s' is on the page but not in this section." % name,
                                 "Mention the entity inside the section it was planned for."))
            elif normalize(name) not in missing_names:
                missing_names.add(normalize(name))
                problems.append(("fail", "section: %s" % s.get("heading"),
                                 "Entity '%s' is not on the page." % name,
                                 "Mention the entity inside the section it was planned for."))
    return problems, "All %d planned entities are covered." % count


def check_banned_phrases(c):
    problems = []
    seen = set()
    phrases = []
    for p in list(c.config.get("banned_phrases") or []) + BUILTIN_BANNED:
        if isinstance(p, str) and normalize(p) and normalize(p) not in seen:
            seen.add(normalize(p))
            phrases.append(normalize(p))
    sources = [("visible text", c.page.text), ("title", c.page.title or ""),
               ("meta description", c.page.meta or "")]
    for label, raw in sources:
        norm = normalize(raw)
        for p in phrases:
            if p in norm:
                problems.append(("fail", label, "Banned phrase found: '%s'" % p,
                                 "Rewrite the sentence in plain words without this phrase."))
        if EM_DASH in raw:
            problems.append(("fail", label, "An em dash is in the text.",
                             "Rewrite with a comma, a colon or two sentences."))
    return problems, "No banned phrases or em dashes."


def check_facts_lock(c):
    nums, pcts, units = facts_sets(c.facts)
    problems = []
    seen = set()
    sources = [("visible text", c.page.text), ("title", c.page.title or ""),
               ("meta description", c.page.meta or "")]
    total = 0
    for label, text in sources:
        for cl in extract_claims(text):
            total += 1
            if cl["kind"] in ("currency", "number"):
                ok = cl["key"] in nums
            elif cl["kind"] == "percent":
                ok = cl["key"] in pcts
            else:
                ok = cl["key"] in units
            if ok:
                continue
            ident = (cl["kind"], cl["key"])
            if ident in seen:
                continue
            seen.add(ident)
            ctx = clean_out(context_words(text, cl["start"]))
            problems.append(("fail", label,
                             "Claim '%s' is not in the facts file. Context: \"%s\"" % (cl["raw"].strip(), ctx),
                             "Remove the claim, or use the exact figure from the facts file. "
                             "If the page needs it, add it to to-check.json."))
    return problems, "All %d number claims match the facts file." % total


def check_img_alt(c):
    problems = []
    imgs = c.page.elements("img")
    for img in imgs:
        if not (img.attrs.get("alt") or "").strip():
            problems.append(("fail", "img: %s" % (img.attrs.get("src") or "no src"),
                             "The image has no alt text.",
                             "Add a short alt that describes the image."))
    return problems, "All %d images have alt text." % len(imgs)


def check_schema_parses(c):
    if c.schema_error is not None:
        return [("fail", "schema.json", "schema.json does not parse as JSON: %s" % clean_out(c.schema_error),
                 "Fix the JSON syntax. Other schema checks are skipped until it parses.")], None
    if not isinstance(c.schema, (dict, list)):
        return [("fail", "schema.json", "schema.json is not an object or a list.",
                 "Write one JSON-LD object with @graph, or a list of objects.")], None
    return [], "schema.json parses, %d nodes found." % len(c.nodes)


def check_schema_required(c):
    if c.schema_error is not None:
        return [], None
    problems = []
    for node in c.nodes:
        for t, props in required_props(get_types(node)):
            label = node_label(node, t)
            for p in props:
                if is_empty(node.get(p)):
                    problems.append(("fail", "schema: %s" % label,
                                     "%s is missing required property '%s'." % (t, p),
                                     "Add '%s' to the %s node." % (p, t)))
            if t == "BreadcrumbList" and not is_empty(node.get("itemListElement")):
                items = node.get("itemListElement")
                if isinstance(items, dict):
                    items = [items]
                for i, it in enumerate(items if isinstance(items, list) else []):
                    last = i == len(items) - 1
                    if not isinstance(it, dict):
                        problems.append(("fail", "schema: %s" % label,
                                         "Breadcrumb item %d is not an object." % (i + 1),
                                         "Use ListItem objects."))
                        continue
                    if it.get("position") is None:
                        problems.append(("fail", "schema: %s" % label,
                                         "Breadcrumb item %d has no position." % (i + 1),
                                         "Add position starting at 1."))
                    nm = it.get("name")
                    if is_empty(nm) and isinstance(it.get("item"), dict):
                        nm = it["item"].get("name")
                    if is_empty(nm):
                        problems.append(("fail", "schema: %s" % label,
                                         "Breadcrumb item %d has no name." % (i + 1),
                                         "Add the page name."))
                    if is_empty(it.get("item")) and not last:
                        problems.append(("fail", "schema: %s" % label,
                                         "Breadcrumb item %d has no item URL (only the last may omit it)." % (i + 1),
                                         "Add the item URL."))
    return problems, "Required properties are present on all %d nodes." % len(c.nodes)


def check_schema_matches_visible(c):
    if c.schema_error is not None:
        return [], None
    page = c.page
    visible_numbers = set(norm_number(m.group(0)) for m in re.finditer(_NUM, page.text))
    visible_digits = re.sub(r"\D", "", page.text)
    problems = []
    seen = set()
    checked = 0
    for node in c.nodes:
        types = get_types(node)
        if "ListItem" in types:
            continue
        label = "/".join(types) or "node"
        props = ["name", "headline", "streetAddress", "addressLocality", "postalCode",
                 "telephone", "price"]
        if "Answer" in types:
            props.append("text")
        for prop in props:
            for val in as_strings(node.get(prop)):
                if not val.strip():
                    continue
                ident = (label, prop, val)
                if ident in seen:
                    continue
                seen.add(ident)
                checked += 1
                if prop == "telephone":
                    digits = re.sub(r"\D", "", val)
                    ok = not digits or digits in visible_digits
                elif prop == "price":
                    num = norm_number(re.sub(r"[^\d.,]", "", val))
                    ok = not num or num in visible_numbers
                else:
                    v = re.sub(r"<[^>]+>", " ", val) if prop == "text" else val
                    ok = norm_phrase(v) in page.norm_text
                if not ok:
                    problems.append(("fail", "schema: %s.%s" % (label, prop),
                                     "Value '%s' is not in the visible text of the page." % clean_out(val[:80]),
                                     "Change the schema value to match the page, or put the text on the page."))
    return problems, "All %d schema values a reader could see are on the page." % checked


def _faq_h3s(c):
    """H3 chunks under H2 headings that contain the word question."""
    out = []
    chunks = c.page.chunks
    for i, ch in enumerate(chunks):
        if ch.kind == "h" and ch.level == 2 and "question" in normalize(ch.text):
            for d in chunks[i + 1:]:
                if d.kind == "h" and d.level <= 2:
                    break
                if d.kind == "h" and d.level == 3:
                    out.append(d)
    return out


def check_faq_matches(c):
    if c.schema_error is not None:
        return [], None
    faqs = [n for n in c.nodes if "FAQPage" in get_types(n)]
    planned = [t for t in (c.brief.get("schema_types") or []) if isinstance(t, str)]
    if not faqs:
        if "FAQPage" in planned:
            return [("warn", "schema.json", "The brief lists FAQPage but the schema has none.",
                     "Add a FAQPage node that mirrors the FAQ section.")], None
        return [], "No FAQPage in the schema, nothing to compare."
    problems = []
    h3_all = [ch for ch in c.page.chunks if ch.kind == "h" and ch.level == 3]
    asked = set()
    count = 0
    for faq in faqs:
        me = faq.get("mainEntity")
        items = me if isinstance(me, list) else ([me] if isinstance(me, dict) else [])
        for q in items:
            if not isinstance(q, dict):
                continue
            name = q.get("name")
            if not isinstance(name, str):
                continue
            count += 1
            asked.add(norm_phrase(name))
            match = [h for h in h3_all if norm_phrase(h.text) == norm_phrase(name)]
            if not match:
                problems.append(("fail", "FAQPage question: %s" % name[:60],
                                 "No visible h3 has exactly this question.",
                                 "Make the schema question and the page h3 identical."))
                continue
            ans = q.get("acceptedAnswer")
            atext = ans.get("text") if isinstance(ans, dict) else None
            nx = next_element(match[0].node)
            if not isinstance(atext, str):
                continue
            if nx is None or nx.tag != "p":
                problems.append(("fail", "FAQPage question: %s" % name[:60],
                                 "The element after the h3 is not a paragraph, so the answer cannot match.",
                                 "Put the answer in a <p> directly after the h3."))
            elif norm_phrase(re.sub(r"<[^>]+>", " ", atext)) != norm_phrase(text_of(nx)):
                problems.append(("fail", "FAQPage question: %s" % name[:60],
                                 "The schema answer is not the same text as the paragraph after the h3.",
                                 "Copy the page paragraph into the schema answer word for word."))
    for h in _faq_h3s(c):
        if norm_phrase(h.text) not in asked:
            problems.append(("warn", "h3: %s" % h.text,
                             "This FAQ question is on the page but not in the FAQPage schema.",
                             "Add it to the FAQPage mainEntity list."))
    return problems, "FAQPage matches the page (%d questions)." % count


def _resolves(c, path, valid):
    if path in valid:
        return True
    if "." in path.rsplit("/", 1)[-1] and ".." not in path:
        return os.path.isfile(os.path.join(c.pages_path, path.lstrip("/")))
    return False


def check_internal_links(c):
    brief_path = norm_path(c.brief.get("url_path") or "/") if c.brief.get("url_path") else None
    valid = set(c.pages)
    if brief_path:
        valid.add(brief_path)
    problems = []
    anchors = [e for e in c.page.elements("a") if e.attrs.get("href") is not None]
    seen = set()
    internal = 0
    for a in anchors:
        href = a.attrs.get("href")
        path = href_to_path(href, c.domain)
        if path is None:
            continue
        internal += 1
        if not _resolves(c, path, valid) and href not in seen:
            seen.add(href)
            problems.append(("fail", "link: %s" % href,
                             "The link goes to a page that is not in the site pages folder or the brief.",
                             "Point the link at a page that exists, or remove it."))
    outgoing = c.links.get("outgoing") or []
    for i, o in enumerate(outgoing):
        where = "links.json outgoing[%d]" % i
        if not isinstance(o, dict):
            problems.append(("fail", where, "Outgoing entry is not an object.", "Use anchor, target and sentence."))
            continue
        target = o.get("target") or ""
        tp = href_to_path(target, c.domain)
        if tp is None:
            problems.append(("fail", where, "Target '%s' is not a root-relative site path." % target,
                             "Use a path that starts with / or the site domain."))
            continue
        if not _resolves(c, tp, valid):
            problems.append(("fail", where, "Target '%s' does not exist in the site pages folder." % target,
                             "Pick a target page that exists."))
        anchor = norm_phrase(o.get("anchor") or "")
        inserted = False
        for a in anchors:
            if href_to_path(a.attrs.get("href"), c.domain) == tp and norm_phrase(text_of(a)) == anchor:
                inserted = True
                break
        if not inserted:
            problems.append(("fail", where,
                             "Anchor '%s' is not linked to %s in draft.html." % (o.get("anchor"), target),
                             "Insert the link into the draft with exactly this anchor text."))
    return problems, "%d internal links and %d planned outgoing links resolve." % (internal, len(outgoing))


def check_incoming_sources(c):
    problems = []
    brief_path = norm_path(c.brief.get("url_path")) if c.brief.get("url_path") else None
    incoming = c.links.get("incoming") or []
    for i, inc in enumerate(incoming):
        where = "links.json incoming[%d]" % i
        if not isinstance(inc, dict):
            problems.append(("fail", where, "Incoming entry is not an object.",
                             "Use source_page, anchor, target, sentence and new_sentence."))
            continue
        sp = inc.get("source_page") or ""
        path = href_to_path(sp, c.domain)
        page = source_page(c, path) if path else None
        if page is None:
            problems.append(("fail", where, "Source page '%s' is not in the site pages folder." % sp,
                             "Pick a source page that exists."))
        else:
            sentence = norm_phrase(inc.get("sentence") or "")
            if not sentence or sentence not in page.norm_text:
                problems.append(("fail", where,
                                 "The sentence is not in the visible text of %s, so a person cannot find it." % sp,
                                 "Copy a sentence from the source page word for word."))
        target = inc.get("target") or ""
        tp = href_to_path(target, c.domain)
        if brief_path and tp != brief_path:
            problems.append(("fail", where,
                             "Target '%s' is not this page (%s)." % (target, brief_path),
                             "Incoming links must point at the page being built."))
    return problems, "All %d incoming link sources and sentences are findable." % len(incoming)


def check_to_check_listed(c):
    if c.to_check_state == "missing":
        return [("warn", "to-check.json", "to-check.json is missing.",
                 "Write to-check.json, as an empty list when there are no open claims.")], None
    if c.to_check_state == "badjson":
        return [("warn", "to-check.json", "to-check.json is not valid JSON.",
                 "Write a JSON list of {claim, why, where} objects.")], None
    if c.to_check_state == "notlist":
        return [("warn", "to-check.json", "to-check.json is not a JSON list.",
                 "Write a JSON list of {claim, why, where} objects.")], None
    return [], "to-check.json lists %d claims." % len(c.to_check)


CHECKS = [
    ("title_length", "writer", check_title_length),
    ("meta_length", "writer", check_meta_length),
    ("one_h1", "writer", check_one_h1),
    ("primary_query_placement", "writer", check_primary_query_placement),
    ("brief_headings", "writer", check_brief_headings),
    ("query_in_heading", "writer", check_query_in_heading),
    ("answer_first", "writer", check_answer_first),
    ("orphan_opener", "writer", check_orphan_opener),
    ("entity_coverage", "writer", check_entity_coverage),
    ("banned_phrases", "writer", check_banned_phrases),
    ("facts_lock", "writer", check_facts_lock),
    ("img_alt", "writer", check_img_alt),
    ("schema_parses", "schema", check_schema_parses),
    ("schema_required", "schema", check_schema_required),
    ("schema_matches_visible", "schema", check_schema_matches_visible),
    ("faq_matches", "schema", check_faq_matches),
    ("internal_links", "linker", check_internal_links),
    ("incoming_sources", "linker", check_incoming_sources),
    ("to_check_listed", "writer", check_to_check_listed),
]


def run_checks(c):
    entries = []
    for cid, owner, fn in CHECKS:
        problems, ok = fn(c)
        for status, where, detail, fix in problems:
            entries.append({"id": cid, "status": status, "owner": owner,
                            "where": clean_out(where), "detail": clean_out(detail), "fix": fix})
        if not problems and ok is not None:
            entries.append({"id": cid, "status": "pass", "owner": owner,
                            "where": "page", "detail": clean_out(ok), "fix": ""})
    return entries


def build_report(entries, round_no):
    summary = {"fail": 0, "warn": 0, "pass": 0}
    for e in entries:
        summary[e["status"]] += 1
    return {"pass": summary["fail"] == 0, "round": round_no, "summary": summary, "checks": entries}


def write_json(path, data):
    with io.open(path, "w", encoding="utf-8") as f:
        f.write(json.dumps(data, indent=2, ensure_ascii=False) + "\n")


def run_qa(project, slug, round_no=None):
    c = build_ctx(project, slug)
    report = build_report(run_checks(c), round_no)
    write_json(os.path.join(c.out_path, "qa.json"), report)
    if round_no is not None:
        write_json(os.path.join(c.out_path, "qa-round-%d.json" % round_no), report)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(prog="qa.py", description="Deterministic QA gate for a drafted page.")
    parser.add_argument("--project", required=True, help="folder that holds seo-team.config.json")
    parser.add_argument("--slug", required=True, help="page slug (folder under the output dir)")
    parser.add_argument("--round", type=int, default=None, dest="round_no",
                        help="QA round number; also writes qa-round-N.json")
    args = parser.parse_args(argv)
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass
    try:
        report = run_qa(args.project, args.slug, args.round_no)
    except InputError as e:
        sys.stderr.write("qa.py: %s\n" % clean_out(e))
        return 2
    except Exception as e:
        sys.stderr.write("qa.py: internal error: %s\n" % clean_out(e))
        return 2
    for e in report["checks"]:
        if e["status"] != "pass":
            print("%s %s [%s] %s: %s" % (e["status"].upper(), e["id"], e["owner"], e["where"], e["detail"]))
    if report["pass"]:
        print("PASS")
        return 0
    print("FAIL: %d checks" % report["summary"]["fail"])
    return 1


if __name__ == "__main__":
    sys.exit(main())
