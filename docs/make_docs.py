"""Render docs/pipeline.html and docs/qa-report.html from the loop demo.

Run from the repo root:  python3 docs/make_docs.py
Then screenshot each HTML file (any headless browser) to the matching .png.
"""
import html
import json
import os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEMO = os.path.join(ROOT, "examples", "piano-care", "loop-demo", "piano-tuning")
DOCS = os.path.join(ROOT, "docs")

CSS = """
body{margin:0;background:#fff;color:#111827;font:15px/1.45 -apple-system,BlinkMacSystemFont,"Segoe UI",Helvetica,Arial,sans-serif}
.wrap{padding:36px 40px;width:1120px}
h1{font-size:24px;margin:0 0 4px}
.sub{color:#6b7280;margin:0 0 24px}
"""


def pipeline():
    steps = [
        ("Researcher", "queries, questions, entities", "research.json"),
        ("Strategist", "one query per heading, facts needed", "brief.json"),
        ("Writer", "answer first, facts file only", "draft.html + to-check.json"),
        ("Linker", "links out, edits for pages that link in", "links.json"),
        ("Schema", "JSON-LD from visible text", "schema.json"),
        ("QA gate", "qa.py + buyer read", "qa.json"),
        ("Package", "publish files", "page.html, page.md, ..."),
    ]
    boxes = []
    for i, (name, what, out) in enumerate(steps):
        cls = "box gate" if name == "QA gate" else "box"
        boxes.append(
            '<div class="%s"><div class="n">%d</div><b>%s</b><span>%s</span><code>%s</code></div>'
            % (cls, i + 1, name, what, html.escape(out))
        )
    css = CSS + """
.row{display:flex;gap:10px;align-items:stretch}
.box{flex:1;border:1px solid #d1d5db;border-radius:10px;padding:14px 12px;background:#f9fafb;display:flex;flex-direction:column;gap:6px;position:relative}
.box b{font-size:16px}.box span{color:#4b5563;font-size:13px}
.box code{font-size:12px;color:#1d4ed8;background:#eff6ff;border-radius:6px;padding:3px 6px;margin-top:auto}
.n{position:absolute;top:-10px;left:-8px;background:#111827;color:#fff;border-radius:50%;width:22px;height:22px;font-size:12px;display:flex;align-items:center;justify-content:center}
.gate{border:2px solid #b91c1c;background:#fef2f2}
.loop{margin:18px 0 0 0;display:flex;gap:16px}
.note{flex:1;border-left:4px solid #b91c1c;padding:8px 14px;background:#fff7f7;font-size:14px}
.note.facts{border-color:#047857;background:#f0fdf4}
"""
    body = (
        '<div class="wrap"><h1>seo-page-team: one page, six subagents, one gate</h1>'
        '<p class="sub">Each step reads the previous file. Nothing is published.</p>'
        '<div class="row">%s</div><div class="loop">'
        '<div class="note"><b>Fail?</b> Each failing check names its owner (writer, linker or schema). '
        'Only that agent fixes it, then QA runs again. Up to max_qa_rounds (default 3), then a human decides.</div>'
        '<div class="note facts"><b>Facts lock.</b> Every price, number and duration on the page must be in '
        'brand-facts.md. Anything else goes to CHECK-BEFORE-PUBLISHING.md, not onto the page.</div>'
        "</div></div>" % "".join(boxes)
    )
    return "<!doctype html><meta charset=utf-8><style>%s</style>%s" % (css, body)


def qa_report():
    r1 = json.load(open(os.path.join(DEMO, "qa-round-1.json")))
    r2 = json.load(open(os.path.join(DEMO, "qa-round-2.json")))
    rows = []
    for c in r1["checks"]:
        if c["status"] == "pass":
            continue
        rows.append(
            '<tr class="%s"><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'
            % (c["status"], c["status"].upper(), c["id"], c["owner"], html.escape(c["detail"][:120]))
        )
    css = CSS + """
.cols{display:flex;gap:16px;margin-bottom:18px}
.card{flex:1;border-radius:10px;padding:14px 16px;border:1px solid #d1d5db}
.card.f{background:#fef2f2;border-color:#fca5a5}.card.p{background:#f0fdf4;border-color:#86efac}
.card b{font-size:20px;display:block}
table{border-collapse:collapse;width:100%;font-size:13px}
td{border-bottom:1px solid #e5e7eb;padding:7px 8px;vertical-align:top}
tr.fail td:first-child{color:#b91c1c;font-weight:700}tr.warn td:first-child{color:#b45309;font-weight:700}
td:nth-child(2){font-family:ui-monospace,Menlo,monospace}
"""
    body = (
        '<div class="wrap"><h1>QA loop on a deliberately broken draft</h1>'
        '<p class="sub">Sample site: a made-up piano tuner. Round 1 is the broken draft; the writer agent fixed only its own failures.</p>'
        '<div class="cols"><div class="card f"><b>Round 1: FAIL</b>%d fails, %d warnings</div>'
        '<div class="card p"><b>Round 2: PASS</b>%d fails, %d warnings, %d checks passed</div></div>'
        "<table>%s</table></div>"
        % (
            r1["summary"]["fail"], r1["summary"]["warn"],
            r2["summary"]["fail"], r2["summary"]["warn"], r2["summary"]["pass"],
            "".join(rows),
        )
    )
    return "<!doctype html><meta charset=utf-8><style>%s</style>%s" % (css, body)


if __name__ == "__main__":
    with open(os.path.join(DOCS, "pipeline.html"), "w") as f:
        f.write(pipeline())
    with open(os.path.join(DOCS, "qa-report.html"), "w") as f:
        f.write(qa_report())
    print("wrote docs/pipeline.html and docs/qa-report.html")
