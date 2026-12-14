# seo-page-team

A Claude Code plugin that builds one SEO page at a time with a team of
subagents. A researcher, strategist, writer, linker, schema writer and QA
agent each do one job. A plain Python gate checks the draft and sends it back
to the agent that broke it. Every price and number on the page has to come from
your own facts file.

![Pipeline: researcher, strategist, writer, linker, schema, QA gate, package](docs/pipeline.png)

Give it a keyword (`piano tuning`) for a new page, or a path (`/pricing/`) to
refresh one. You get a folder you can review and paste into your site:

| File | What it is |
| --- | --- |
| `page.html` | The page, with JSON-LD and a canonical link in `<head>` |
| `page.md` | A markdown twin of the visible content |
| `schema.jsonld` | The structured data on its own |
| `meta.json` | Title, meta description, canonical, Open Graph fields |
| `links.csv` | Links added to the page, plus the sentences on your other pages that should link to it |
| `llms-line.txt` | One line for your `/llms.txt` |
| `CHECK-BEFORE-PUBLISHING.md` | Claims left out, QA warnings, research limits, edits to make on other pages |
| `qa-report.md` | Every QA round, readable |

## What is different here

Other open-source Claude SEO and blog projects already do a lot. The closest
is [claude-blog](https://github.com/AgriciDaniel/claude-blog): it researches,
writes answer-first blog posts, has a reviewer agent that blocks weak posts, and
checks JSON-LD against the page. If you write blog posts, look at it first.

seo-page-team is narrower:

- **A facts lock.** You write `brand-facts.md` once: prices, durations, areas,
  hours, what you don't offer. The gate pulls every currency amount,
  percentage, multi-digit number and number-with-unit off the page and fails
  any that isn't in that file. A claim the writer wanted but couldn't support
  goes to `CHECK-BEFORE-PUBLISHING.md` instead of onto the page.
- **Service and product pages on a site you already have.** The linker reads
  your saved pages, adds links out of the new page, and lists the exact
  sentences on existing pages that should link in, with the new HTML for each.
- **A gate you can read.** `qa.py` is about 1,300 lines of standard-library
  Python with 19 checks. No browser, no pip install. Each failure names the
  agent that owns it, and only that agent is asked to fix it.
- **One query per heading.** The brief maps each search query to a heading and
  says what the first sentence under it must answer. The gate checks the
  heading carries the query and the first paragraph answers it.

## Install

You need Claude Code and Python 3.9 or newer. In Claude Code:

```
/plugin marketplace add umerdarazkha-debug/seo-page-team
/plugin install seo-page-team@seo-page-team
```

To try it without installing, clone the repo, copy `examples/piano-care` to a
folder outside the clone, and start Claude Code there with
`claude --plugin-dir /path/to/seo-page-team`. Run it from inside the plugin
folder and Claude Code may refuse the writes to `out/`.

## Use

1. In your project folder, create `seo-team.config.json` (copy
   [examples/piano-care/seo-team.config.json](examples/piano-care/seo-team.config.json)),
   a `brand-facts.md`, and a folder of your site's pages saved as HTML
   (`site/pricing/index.html` is `/pricing/`).
2. Optional: a Search Console export as CSV (`query,page,clicks,impressions,position`)
   in `gsc_file`. That is the only place search numbers come from. Without it
   the researcher says so and never estimates volumes.
3. Run `/seo-page-team:page-team piano tuning` (or a `/path/` to refresh).
4. Read `CHECK-BEFORE-PUBLISHING.md`, then copy the page into your site.

Set `checkpoint_after_brief: true` to approve the headings before any writing
starts. `max_qa_rounds` (default 3) caps the loop; after that a human decides.

## The QA gate

![QA loop: round 1 fails 7 checks on a broken draft, round 2 passes](docs/qa-report.png)

`skills/page-team/scripts/qa.py --project . --slug <slug> [--round N]` exits 0
on pass, 1 on fail, 2 on bad input. Checks, with the agent that fixes each:

| Check | Owner | Fails when |
| --- | --- | --- |
| title_length | writer | title is outside 30 to 60 characters |
| meta_length | writer | meta description is outside 120 to 158 characters |
| one_h1 | writer | there isn't exactly one H1 |
| primary_query_placement | writer | the main query is missing from the title or H1 |
| brief_headings | writer | a heading from the brief is missing |
| query_in_heading | writer | a heading carries less than 2/3 of its target query's words |
| answer_first | writer | an H2 opens with a filler line, or the first 60 words don't answer the heading |
| orphan_opener | writer | a section opens with It, This, They, These, That or Those |
| entity_coverage | writer | an entity from the brief is missing, or not in a heading when it should be |
| banned_phrases | writer | a phrase from your list or a built-in cliche, or an em dash, appears |
| facts_lock | writer | a price or number isn't in brand-facts.md |
| img_alt | writer | an image has no alt text |
| schema_parses | schema | schema.json isn't valid JSON |
| schema_required | schema | a type is missing its required properties |
| schema_matches_visible | schema | a name, price, phone, address or FAQ value isn't on the page |
| faq_matches | schema | FAQ questions and answers differ from the page's H3s and answers |
| internal_links | linker | a link points to a page that doesn't exist, or a planned link wasn't inserted |
| incoming_sources | linker | a suggested edit's sentence isn't on the page it names |
| to_check_listed | writer | to-check.json is missing (warning) |

The QA agent then reads the page as a buyer and adds warnings (missing price,
unclear next step, claims the facts file doesn't support). Warnings never change
pass or fail.

## Sample run

[examples/piano-care/](examples/piano-care/) is a made-up piano tuner on
`example.com` with 12 existing pages and a facts file.

- [out/piano-tuning/](examples/piano-care/out/piano-tuning/) is a real run of
  `/seo-page-team:page-team piano tuning` with the plugin's own subagents. It
  passed QA in round 1 with 5 buyer-read warnings. Nothing in it was edited
  by hand.
- [loop-demo/piano-tuning/](examples/piano-care/loop-demo/piano-tuning/)
  starts from that draft, broken on purpose: a filler opener, an
  invented £99 price, "60 minutes" instead of 90, three banned phrases, an em
  dash and a "same day" promise the facts file rules out. Round 1 failed 7
  checks. The writer agent fixed them and round 2 passed. The gate can't see
  "same day" because it isn't a number; the buyer read flagged it, and the
  writer removed it. `draft-original.html` is the draft before it was broken.

The business is invented, but the research was real: `research.json` names the
public UK pages the researcher read (piano makers, a music retailer, a tuner
and the UK tuners' trade body), and the page mentions that trade body.

## What was tested and what wasn't

Tested:

- 57 unit tests (`python3 -m unittest discover -s tests`) on Python 3.9.6:
  the gate on a good and a bad fixture, the link finder, and the packager.
- `claude plugin validate .` passes.
- The two runs above, headless (`claude -p --plugin-dir`, Opus as the
  orchestrator), with web search on, on the made-up site only, in a copy of
  `examples/piano-care` outside the repo. The session transcripts show the
  orchestrator calling `seo-page-team:researcher`, `strategist`, `writer`,
  `linker`, `schema` and `qa`, and editing no page files itself.

Not tested:

- Any real website or real Search Console export.
- Refresh mode (a URL or `/path/` as input): written, never run end to end.
- `checkpoint_after_brief: true` in an interactive session.
- Install through `/plugin marketplace add` (the runs used `--plugin-dir`).
- Python versions other than 3.9.6.

Known limits:

- The facts lock checks that each number exists somewhere in the facts file,
  not that it sits next to the right service. A standard tuning priced at the
  pitch raise price would pass the gate; the buyer read is the only check on
  that.
- The facts lock checks numbers only. A general claim with no number ("humidity
  moves pitch") can reach the page; the writer prompt and the buyer read
  catch some, and the sample run listed four such statements for a human to check.
- The linker picked two weak incoming anchors in the sample run ("twice a year"
  for a tuning page). The prompt was tightened afterwards; that change has not
  been re-run.
- Research quality depends on the search tools your session has. No People
  Also Ask box or AI answer was available in the sample run, and the research
  file says so.
- `llms.txt` and markdown twins are cheap to publish, but there is no public
  evidence that they help rankings.

## Layout

```
.claude-plugin/       plugin.json, marketplace.json
agents/               researcher, strategist, writer, linker, schema, qa
skills/page-team/     SKILL.md (orchestrator), scripts/, references/contracts.md
examples/piano-care/  sample site, facts file, config, real output
tests/                unit tests and fixtures
docs/                 images and the script that renders them
```

## License

MIT
