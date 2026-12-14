# File contracts

Every agent and script reads and writes these files. Paths are relative to the
project folder (the folder that holds `seo-team.config.json`). Never write an
absolute path into any of these files.

## seo-team.config.json

```json
{
  "site_name": "Example Co",
  "domain": "https://www.example.com",
  "facts_file": "brand-facts.md",
  "voice_notes": "Plain, friendly, second person. Short sentences.",
  "pages_dir": "site",
  "gsc_file": null,
  "banned_phrases": ["game-changer", "delve"],
  "output_dir": "out",
  "checkpoint_after_brief": false,
  "max_qa_rounds": 3,
  "page_type": "Service"
}
```

- `pages_dir`: folder of saved HTML pages of the existing site. The URL path is
  the file path: `site/index.html` is `/`, `site/pricing/index.html` is
  `/pricing/`, `site/pricing.html` is also `/pricing/`.
- `gsc_file`: optional CSV export with columns `query,page,clicks,impressions,position`
  (extra columns ignored). The only allowed source of search numbers.
- `page_type`: default schema type for the main entity (`Service`, `Product`,
  `Article`, `LocalBusiness`, ...). The brief may override it.

## brand-facts.md

Plain markdown written by the site owner. Every price, number, duration,
guarantee, location, opening hour and feature the page states must be in this
file. If the writer needs a fact that is not there, the claim goes to
`to-check.json` and stays out of the page.

## out/<slug>/research.json (researcher)

```json
{
  "input": {"mode": "keyword", "value": "piano tuning"},
  "tools_used": ["WebSearch", "WebFetch"],
  "limits": ["No search volume data: no gsc_file and no keyword tool."],
  "primary_query": "piano tuning",
  "queries": [
    {"query": "how much does piano tuning cost", "source": "people-also-ask", "intent": "price", "impressions": null}
  ],
  "questions": ["How often should a piano be tuned?"],
  "entities": [{"name": "pitch raise", "why": "named in 7 of the top 10 results", "source": "serp"}],
  "competitors": [{"url": "https://...", "covers": ["cost", "how often"]}],
  "existing_page": null
}
```

`source` is one of `serp`, `people-also-ask`, `ai-answer`, `gsc-file`,
`existing-page`, `inferred`. `impressions` is a number only when it came from
`gsc_file`; otherwise `null`. In refresh mode `existing_page` holds
`{"path", "title", "h1", "headings": [], "keep": [], "queries_from_gsc": []}`.

## out/<slug>/brief.json (strategist)

```json
{
  "slug": "piano-tuning",
  "url_path": "/piano-tuning/",
  "page_type": "Service",
  "primary_query": "piano tuning",
  "title": "Piano Tuning in Riverton | Example Co",
  "meta_description": "120 to 158 characters...",
  "h1": "Piano Tuning in Riverton",
  "intro_requirement": "One line saying what the business is and what this page offers.",
  "sections": [
    {
      "heading": "How much does piano tuning cost?",
      "level": 2,
      "target_query": "piano tuning cost",
      "answer_requirement": "State the standard tuning price and what it includes in the first sentence.",
      "entities": ["pitch raise"],
      "facts_needed": ["standard tuning price"]
    }
  ],
  "faq": [{"question": "Do you tune digital pianos?", "target_query": "tune digital piano"}],
  "entities": [{"name": "pitch raise", "placement": "heading"}],
  "schema_types": ["Service", "FAQPage", "BreadcrumbList"],
  "cta": "Book a tuning",
  "buyer_check": ["Price on page", "Area served stated", "How to book"]
}
```

- `placement` is `heading` (must appear in an H2 or H3) or `body`.
- FAQ questions are written into the page as H3 headings under one H2 that
  contains the word "questions" (for example "Piano tuning questions").

## out/<slug>/draft.html (writer, then linker)

A full HTML document:

- `<title>` and `<meta name="description">` copied from the brief (the writer
  may tighten them to pass the length checks and must update brief.json to match).
- One `<h1>`.
- Each brief section as `<h2>` or `<h3>` with the exact brief heading text,
  followed by its content. The first element after each H2 is a `<p>` that
  answers the heading directly.
- FAQ: H2 with "questions", then each question as `<h3>` followed by one `<p>` answer.
- Internal links as root-relative `href="/path/"`.
- Every `<img>` has an `alt`.

## out/<slug>/to-check.json (writer)

```json
[{"claim": "Same-day tuning", "why": "Not in brand-facts.md", "where": "Booking section"}]
```

Claims the page wanted but the facts file does not support. They are left out
of the page. Empty list `[]` when there are none.

## out/<slug>/schema.json (schema)

One JSON-LD object with `@context` and `@graph`, or a list of objects. Every
string value a reader could see (names, FAQ questions and answers, prices,
phone, address parts, headline) must appear in the visible text of draft.html.
Values come from brand-facts.md and the draft only.

## out/<slug>/links-candidates.json (links.py)

Written by `links.py suggest`. The linker reads it and picks.

## out/<slug>/links.json (linker)

```json
{
  "outgoing": [
    {"anchor": "pitch raise", "target": "/blog/what-is-a-pitch-raise/", "sentence": "If your piano is far below pitch, it needs a pitch raise first."}
  ],
  "incoming": [
    {"source_page": "/piano-repair/", "anchor": "piano tuning", "target": "/piano-tuning/",
     "sentence": "Most repairs end with a piano tuning.",
     "new_sentence": "Most repairs end with a <a href=\"/piano-tuning/\">piano tuning</a>."}
  ]
}
```

Outgoing links are already inserted into draft.html by the linker. Incoming
links are edits for a human to make on existing pages.

## out/<slug>/qa.json and qa-round-N.json (qa.py)

```json
{
  "pass": false,
  "round": 1,
  "summary": {"fail": 2, "warn": 1, "pass": 18},
  "checks": [
    {"id": "answer_first", "status": "fail", "owner": "writer",
     "where": "h2: How much does piano tuning cost?",
     "detail": "First paragraph starts with a filler opener: 'When it comes to'",
     "fix": "Open with the direct answer, for example the price and what it includes."}
  ]
}
```

`owner` is `writer`, `schema` or `linker`: the agent that must fix it.
`status` is `pass`, `fail` or `warn`. `pass` is true only when no check fails.

## Final package in out/<slug>/ (package.py)

| File | What it is |
| --- | --- |
| page.html | draft.html with the JSON-LD in `<head>` and a canonical link |
| page.md | Markdown twin of the visible content |
| schema.jsonld | The JSON-LD alone |
| meta.json | title, description, canonical, h1, slug, og fields |
| links.csv | direction, source, target, anchor, sentence, new_sentence |
| llms-line.txt | One line for /llms.txt |
| CHECK-BEFORE-PUBLISHING.md | to-check.json, qa warnings and research limits |
| qa-report.md | Every QA round, readable |
