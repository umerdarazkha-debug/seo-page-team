import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPTS = os.path.join(ROOT, "skills", "page-team", "scripts")
QA = os.path.join(SCRIPTS, "qa.py")
FIXTURE = os.path.join(HERE, "fixtures", "qa")
sys.path.insert(0, SCRIPTS)

import qa  # noqa: E402

POUND = "\u00a3"
EM = "\u2014"

BAD_MUST_FAIL = [
    "title_length", "meta_length", "one_h1", "answer_first", "orphan_opener",
    "entity_coverage", "banned_phrases", "facts_lock", "schema_matches_visible",
    "faq_matches", "internal_links", "incoming_sources",
]


class TempProject(object):
    """A throwaway copy of the fixture project so the fixtures stay clean."""

    def __enter__(self):
        self.tmp = tempfile.mkdtemp(prefix="qa-test-")
        self.project = os.path.join(self.tmp, "proj")
        shutil.copytree(FIXTURE, self.project)
        return self

    def __exit__(self, *exc):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def out(self, slug):
        return os.path.join(self.project, "out", slug)


def run_cli(project, slug, *extra):
    cmd = [sys.executable, QA, "--project", project, "--slug", slug] + list(extra)
    p = subprocess.run(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                       universal_newlines=True, encoding="utf-8")
    return p.returncode, p.stdout, p.stderr


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


class GoodAndBadFixtures(unittest.TestCase):
    def test_good_passes_every_check(self):
        with TempProject() as t:
            rc, out, err = run_cli(t.project, "good")
            self.assertEqual(rc, 0, out + err)
            self.assertTrue(out.strip().endswith("PASS"))
            report = load(os.path.join(t.out("good"), "qa.json"))
            self.assertTrue(report["pass"])
            bad = [e for e in report["checks"] if e["status"] != "pass"]
            self.assertEqual(bad, [])
            ids = [e["id"] for e in report["checks"]]
            self.assertEqual(ids, [c[0] for c in qa.CHECKS])

    def test_bad_fails_expected_checks(self):
        with TempProject() as t:
            rc, out, err = run_cli(t.project, "bad")
            self.assertEqual(rc, 1, out + err)
            self.assertIn("FAIL:", out.strip().splitlines()[-1])
            report = load(os.path.join(t.out("bad"), "qa.json"))
            self.assertFalse(report["pass"])
            failed = set(e["id"] for e in report["checks"] if e["status"] == "fail")
            for cid in BAD_MUST_FAIL:
                self.assertIn(cid, failed, "expected a fail for %s" % cid)
            for e in report["checks"]:
                for key in ("id", "status", "owner", "where", "detail", "fix"):
                    self.assertIn(key, e)
                self.assertIn(e["owner"], ("writer", "schema", "linker"))

    def test_bad_facts_lock_names_invented_claims(self):
        with TempProject() as t:
            run_cli(t.project, "bad")
            report = load(os.path.join(t.out("bad"), "qa.json"))
            details = " ".join(e["detail"] for e in report["checks"]
                               if e["id"] == "facts_lock" and e["status"] == "fail")
            self.assertIn(POUND + "99", details)
            self.assertIn("24 hours", details)

    def test_no_absolute_paths_or_em_dashes_in_output(self):
        with TempProject() as t:
            for slug in ("good", "bad"):
                rc, out, err = run_cli(t.project, slug, "--round", "1")
                with open(os.path.join(t.out(slug), "qa.json"), encoding="utf-8") as f:
                    text = f.read()
                self.assertNotIn(t.tmp, text)
                self.assertNotIn(t.tmp, out)
                self.assertNotIn(EM, text)
                self.assertNotIn(EM, out)

    def test_round_writes_round_file(self):
        with TempProject() as t:
            rc, out, err = run_cli(t.project, "good", "--round", "2")
            self.assertEqual(rc, 0)
            a = load(os.path.join(t.out("good"), "qa.json"))
            b = load(os.path.join(t.out("good"), "qa-round-2.json"))
            self.assertEqual(a, b)
            self.assertEqual(b["round"], 2)

    def test_no_round_writes_only_qa_json(self):
        with TempProject() as t:
            run_cli(t.project, "good")
            self.assertTrue(os.path.isfile(os.path.join(t.out("good"), "qa.json")))
            names = os.listdir(t.out("good"))
            self.assertFalse([n for n in names if n.startswith("qa-round")])

    def test_exit_2_on_missing_brief(self):
        with TempProject() as t:
            os.remove(os.path.join(t.out("good"), "brief.json"))
            rc, out, err = run_cli(t.project, "good")
            self.assertEqual(rc, 2)
            self.assertIn("brief.json", err)
            self.assertNotIn(t.tmp, err)

    def test_exit_2_on_bad_brief_json(self):
        with TempProject() as t:
            with open(os.path.join(t.out("good"), "brief.json"), "w") as f:
                f.write("{not json")
            rc, out, err = run_cli(t.project, "good")
            self.assertEqual(rc, 2)

    def test_exit_2_on_missing_config(self):
        with TempProject() as t:
            os.remove(os.path.join(t.project, "seo-team.config.json"))
            rc, out, err = run_cli(t.project, "good")
            self.assertEqual(rc, 2)

    def test_exit_2_on_missing_arguments(self):
        p = subprocess.run([sys.executable, QA], stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE, universal_newlines=True)
        self.assertEqual(p.returncode, 2)

    def test_unparseable_schema_is_a_check_fail(self):
        with TempProject() as t:
            with open(os.path.join(t.out("good"), "schema.json"), "w") as f:
                f.write("{broken")
            rc, out, err = run_cli(t.project, "good")
            self.assertEqual(rc, 1, out + err)
            report = load(os.path.join(t.out("good"), "qa.json"))
            fails = [e["id"] for e in report["checks"] if e["status"] == "fail"]
            self.assertEqual(fails, ["schema_parses"])

    def test_missing_to_check_is_a_warning_only(self):
        with TempProject() as t:
            os.remove(os.path.join(t.out("good"), "to-check.json"))
            rc, out, err = run_cli(t.project, "good")
            self.assertEqual(rc, 0)
            report = load(os.path.join(t.out("good"), "qa.json"))
            warns = [e["id"] for e in report["checks"] if e["status"] == "warn"]
            self.assertEqual(warns, ["to_check_listed"])
            self.assertEqual(report["summary"]["warn"], 1)


class NumberClaims(unittest.TestCase):
    def keys(self, text):
        return [(c["kind"], c["key"]) for c in qa.extract_claims(text)]

    def test_currency_commas_and_trailing_zeroes(self):
        self.assertEqual(self.keys("It costs " + POUND + "1,200.00 today"), [("currency", "1200")])
        self.assertEqual(self.keys("$85.50 each"), [("currency", "85.5")])
        self.assertEqual(self.keys("\u20ac9"), [("currency", "9")])

    def test_percent(self):
        self.assertEqual(self.keys("Save 15% or 20 percent"),
                         [("percent", "15%"), ("percent", "20%")])

    def test_units_including_single_digits_and_hyphens(self):
        self.assertEqual(self.keys("a 90-minute visit, 5 days, 25 miles"),
                         [("unit", "90 minute"), ("unit", "5 day"), ("unit", "25 mile")])

    def test_plain_numbers_need_two_digits(self):
        self.assertEqual(self.keys("Step 3 of 12 in 2026"), [("number", "12"), ("number", "2026")])

    def test_facts_sets_match_singular_and_plural(self):
        nums, pcts, units = qa.facts_sets("Takes about 90 minutes. Costs " + POUND + "65. Save 10%.")
        self.assertIn("90 minute", units)
        self.assertIn("65", nums)
        self.assertIn("10%", pcts)
        self.assertIn("90", nums)

    def test_norm_number(self):
        self.assertEqual(qa.norm_number("1,200.00"), "1200")
        self.assertEqual(qa.norm_number("65.50"), "65.5")
        self.assertEqual(qa.norm_number("100"), "100")

    def test_context_words(self):
        text = "one two three four five six seven eight nine ten"
        ctx = qa.context_words(text, text.index("five"))
        self.assertEqual(ctx, "one two three four five six seven eight nine")


class TokensAndNormalizing(unittest.TestCase):
    def test_normalize_quotes_and_case(self):
        self.assertEqual(qa.normalize("  It\u2019s   \u201cGOOD\u201d  "), "it's \"good\"")

    def test_norm_phrase_strips_trailing_punctuation(self):
        self.assertEqual(qa.norm_phrase("How much?  "), "how much")
        self.assertEqual(qa.norm_phrase("Done."), "done")

    def test_stemming(self):
        self.assertEqual(qa.stem_word("tuning"), qa.stem_word("tuned"))
        self.assertEqual(qa.stem_word("tuned"), qa.stem_word("tune"))
        self.assertEqual(qa.stem_word("pianos"), "piano")
        self.assertEqual(qa.stem_word("prices"), qa.stem_word("price"))
        self.assertEqual(qa.stem_word("cost"), "cost")
        self.assertEqual(qa.stem_word("costs"), "cost")

    def test_token_coverage(self):
        found, missing = qa.token_coverage("piano tuning cost", "How much does piano tuning cost?")
        self.assertEqual(missing, [])
        found, missing = qa.token_coverage("piano tuning marlow fen", "Do you tune pianos near Marlow Fen?")
        self.assertEqual(missing, [])
        found, missing = qa.token_coverage("piano tuning cost", "Our prices")
        self.assertEqual(found, [])
        self.assertEqual(missing, ["piano", "tuning", "cost"])

    def test_stopwords_dropped(self):
        words = [w for _, w in qa.token_pairs("How much does the piano cost")]
        self.assertEqual(words, ["piano", "cost"])

    def test_contains_phrase_whole_words(self):
        self.assertTrue(qa.contains_phrase("we explain a pitch raise here", "Pitch Raise"))
        self.assertTrue(qa.contains_phrase("two pitch raises", "pitch raise"))
        self.assertFalse(qa.contains_phrase("a pitch raiser", "pitch raise"))


class VisibleText(unittest.TestCase):
    def test_excludes_script_style_hidden_and_head(self):
        html = (
            "<html><head><title>Head title</title><style>.a{}</style></head><body>"
            "<p>Shown <b>bold</b> text</p>"
            "<script>var secret = 1;</script>"
            "<noscript>no script text</noscript>"
            "<template><p>template text</p></template>"
            "<div hidden>hidden attr</div>"
            "<div aria-hidden=\"true\">aria hidden<span>inner</span></div>"
            "<div aria-hidden=\"false\">aria visible</div>"
            "<style>p{}</style></body></html>"
        )
        text = qa.visible_text(html)
        self.assertIn("Shown bold text", text)
        self.assertIn("aria visible", text)
        for gone in ("Head title", "secret", "no script", "template text", "hidden attr", "aria hidden", "inner"):
            self.assertNotIn(gone, text)

    def test_block_elements_do_not_glue_words(self):
        text = qa.visible_text("<body><h2>Head</h2><p>Body</p><ul><li>One</li><li>Two</li></ul></body>")
        self.assertEqual(text, "Head Body One Two")

    def test_unclosed_paragraphs(self):
        page = qa.Page("<body><h2>Q</h2><p>One<p>Two<h3>R</h3><p>Three</body>")
        kinds = [(c.kind, c.text) for c in page.chunks]
        self.assertEqual(kinds, [("h", "Q"), ("p", "One"), ("p", "Two"), ("h", "R"), ("p", "Three")])

    def test_title_and_meta(self):
        page = qa.Page('<html><head><title> A  title </title>'
                       '<meta name="description" content="Some  text"></head><body></body></html>')
        self.assertEqual(page.title, "A title")
        self.assertEqual(page.meta, "Some text")


class PathMapping(unittest.TestCase):
    def test_file_to_url_path(self):
        self.assertEqual(qa.path_for_file("index.html"), "/")
        self.assertEqual(qa.path_for_file("pricing/index.html"), "/pricing/")
        self.assertEqual(qa.path_for_file("pricing.html"), "/pricing/")
        self.assertEqual(qa.path_for_file("blog/a-b/index.html"), "/blog/a-b/")

    def test_norm_path(self):
        self.assertEqual(qa.norm_path("/pricing"), "/pricing/")
        self.assertEqual(qa.norm_path("/pricing/?x=1#top"), "/pricing/")
        self.assertEqual(qa.norm_path("/pricing.html"), "/pricing/")
        self.assertEqual(qa.norm_path("/index.html"), "/")
        self.assertEqual(qa.norm_path("/files/menu.pdf"), "/files/menu.pdf")

    def test_href_to_path(self):
        d = "https://www.example.com"
        self.assertEqual(qa.href_to_path("/pricing", d), "/pricing/")
        self.assertEqual(qa.href_to_path("https://www.example.com/pricing/#a", d), "/pricing/")
        self.assertEqual(qa.href_to_path("https://www.example.com", d), "/")
        self.assertIsNone(qa.href_to_path("https://other.example.org/x/", d))
        self.assertIsNone(qa.href_to_path("https://www.example.com.evil.net/x/", d))
        self.assertIsNone(qa.href_to_path("mailto:a@b.co", d))
        self.assertIsNone(qa.href_to_path("#top", d))
        self.assertIsNone(qa.href_to_path("//cdn.example.org/x", d))

    def test_build_pages_on_fixture(self):
        pages = qa.build_pages(os.path.join(FIXTURE, "site"))
        self.assertEqual(sorted(pages), ["/", "/blog/what-is-a-pitch-raise/", "/pricing/"])


class SchemaNodes(unittest.TestCase):
    def test_graph_and_nested_nodes(self):
        data = {"@context": "https://schema.org", "@graph": [
            {"@type": "Service", "name": "S",
             "provider": {"@type": "LocalBusiness", "name": "B",
                          "address": {"@type": "PostalAddress", "addressLocality": "X"}},
             "offers": [{"@type": "Offer", "price": "1"}]},
            {"@type": "FAQPage", "mainEntity": [
                {"@type": "Question", "name": "Q",
                 "acceptedAnswer": {"@type": "Answer", "text": "A"}}]},
        ]}
        types = [qa.get_types(n)[0] for n in qa.collect_nodes(data)]
        self.assertEqual(types, ["Service", "LocalBusiness", "PostalAddress", "Offer",
                                 "FAQPage", "Question", "Answer"])

    def test_single_node_and_list(self):
        self.assertEqual(len(qa.collect_nodes({"@context": "x", "@type": "Product", "name": "P"})), 1)
        self.assertEqual(len(qa.collect_nodes([{"@type": "A"}, {"@type": ["B", "C"]}])), 2)
        self.assertEqual(qa.get_types({"@type": ["B", "C"]}), ["B", "C"])

    def test_required_props(self):
        self.assertEqual(qa.required_props(["Service"]), [("Service", ["name", "provider"])])
        self.assertEqual(qa.required_props(["HairSalon"]), [])
        self.assertEqual(qa.required_props(["DaySpaBusiness"]), [("DaySpaBusiness", ["name", "url"])])
        self.assertEqual(qa.required_props(["PetStore"]), [("PetStore", ["name", "url"])])


class StatusCounts(unittest.TestCase):
    def test_summary_counts_and_pass_flag(self):
        entries = [
            {"id": "a", "status": "pass"}, {"id": "b", "status": "warn"},
            {"id": "c", "status": "fail"},
        ]
        report = qa.build_report(entries, 3)
        self.assertEqual(report["summary"], {"fail": 1, "warn": 1, "pass": 1})
        self.assertFalse(report["pass"])
        self.assertEqual(report["round"], 3)
        self.assertTrue(qa.build_report(entries[:2], None)["pass"])


if __name__ == "__main__":
    unittest.main()
