---
name: page-team
description: Build or refresh one SEO page with a team of subagents. Researcher, strategist, writer, schema, linker and QA run in order; a deterministic QA gate sends failing drafts back (up to max_qa_rounds), and every number on the page must come from the brand facts file. Output is a publish package (HTML with JSON-LD, markdown twin, meta, link edits, llms.txt line, check list, QA report). Use when the user says "build a page for <keyword>", "write a service page", "refresh <url>", "seo page team", or "/page-team".
argument-hint: "<keyword> | <url or /path/ to refresh>"
---

# seo-page-team orchestrator

You run the team from the main session. Subagents never start other subagents;
you hand each one its inputs and read its output file before the next step.

Scripts: `"${CLAUDE_SKILL_DIR}/scripts"` (qa.py, links.py, package.py; Python 3.9+,
standard library only). Contracts: `"${CLAUDE_SKILL_DIR}/references/contracts.md"`.
Pass both absolute paths to every subagent, plus the project folder and the slug.

## 0. Set up

1. Find `seo-team.config.json` in the current folder (or the folder the user
   names). If it is missing, ask the user for: site name, domain, a folder of
   saved HTML pages (or skip linking), and a facts file. Write the config from
   their answers; never guess prices or facts.
2. Check the facts file exists and is not empty. Without it the writer can
   state no numbers at all: tell the user before going on.
3. Input: a keyword starts a new page. A URL or a `/path/` that exists in
   `pages_dir` starts refresh mode.
4. Slug: lowercase hyphenated keyword (or the last part of the path). Create
   `<output_dir>/<slug>/`. If it already has files, ask before overwriting.

## 1. Research

Start `seo-page-team:researcher`. When it returns, read research.json. If
`limits` says there was no search tool and no `gsc_file`, tell the user in one
line that queries are inferred.

## 2. Brief

Start `seo-page-team:strategist`. Read brief.json. Check: `url_path` doesn't
clash with an existing page (unless refresh), every section has a
`target_query`, title and meta lengths look right.

If `checkpoint_after_brief` is true, show the user the title, H1, H2 list and
FAQ questions and wait for a yes or changes. Apply changes to brief.json
yourself.

## 3. Draft, schema, links

Run in this order, because each reads the previous output:

1. `seo-page-team:writer` (brief to draft.html + to-check.json)
2. `seo-page-team:linker` (inserts outgoing links, writes links.json)
3. `seo-page-team:schema` (reads the linked draft, writes schema.json)

## 4. QA loop

Round N starts at 1.

1. Start `seo-page-team:qa` with round N.
2. Pass: go to step 5.
3. Fail: group the failing checks by `owner`. Send each owner its own
   failures (the qa.json path and the check ids) and ask it to fix only those.
   Order: writer, then linker, then schema, because a writer change can break
   links and schema. If the writer changed the draft, re-run the schema agent
   even when it had no failures, so FAQ text stays matched.
4. N = N + 1. If N > `max_qa_rounds`, stop the loop. Tell the user which
   checks still fail and package nothing unless they say to (then use
   `--force`).

Never edit qa.json, never skip a check, never weaken the gate to get a pass.

## 5. Package

Run `python3 "${CLAUDE_SKILL_DIR}/scripts/package.py" --project <project> --slug <slug>`.

Then tell the user, in this order:

- PASS after N rounds, and what failed in round 1 if anything.
- The files in `<output_dir>/<slug>/` (page.html, page.md, schema.jsonld,
  meta.json, links.csv, llms-line.txt, CHECK-BEFORE-PUBLISHING.md, qa-report.md).
- The claims left out because the facts file lacks them (to-check.json).
- The edits to make on other pages (incoming links).
- Research limits (for example: no search volumes were used).

Nothing is published anywhere. The user copies the page into their site.
