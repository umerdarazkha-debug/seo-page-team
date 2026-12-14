import csv
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "skills", "page-team", "scripts", "package.py")
FIXTURE = os.path.join(HERE, "fixtures", "lp")

OUTPUTS = ("page.html", "page.md", "schema.jsonld", "meta.json", "links.csv",
           "llms-line.txt", "CHECK-BEFORE-PUBLISHING.md", "qa-report.md")


def run(*args):
    return subprocess.run([sys.executable, SCRIPT] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)


class PackageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.project = os.path.join(self.tmp, "lp")
        shutil.copytree(FIXTURE, self.project)
        self.out = os.path.join(self.project, "out", "piano-tuning")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def read(self, name):
        with open(os.path.join(self.out, name), encoding="utf-8") as fh:
            return fh.read()

    def package(self, *extra):
        return run("--project", self.project, "--slug", "piano-tuning", *extra)

    def set_qa_fail(self):
        with open(os.path.join(self.out, "qa.json"), encoding="utf-8") as fh:
            qa = json.load(fh)
        qa["pass"] = False
        qa["checks"][0]["status"] = "fail"
        with open(os.path.join(self.out, "qa.json"), "w", encoding="utf-8") as fh:
            json.dump(qa, fh)

    def test_refuses_when_qa_fails(self):
        self.set_qa_fail()
        r = self.package()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Refusing", r.stderr)
        self.assertFalse(os.path.exists(os.path.join(self.out, "page.html")))

    def test_force_adds_warning(self):
        self.set_qa_fail()
        r = self.package("--force")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue(self.read("CHECK-BEFORE-PUBLISHING.md").startswith("**WARNING"))
        self.assertTrue(self.read("qa-report.md").startswith("**WARNING"))

    def test_success_lists_files(self):
        r = self.package()
        self.assertEqual(r.returncode, 0, r.stderr)
        names = r.stdout.split()
        for n in OUTPUTS:
            self.assertIn(n, names)
            self.assertTrue(os.path.isfile(os.path.join(self.out, n)))
        self.assertNotIn("**WARNING", self.read("qa-report.md"))

    def test_page_html_single_canonical_and_ldjson(self):
        self.package()
        page = self.read("page.html")
        self.assertEqual(len(re.findall(r'rel="canonical"', page)), 1)
        self.assertIn('<link rel="canonical" href="https://www.example.com/piano-tuning/">', page)
        scripts = re.findall(r'<script type="application/ld\+json">(.*?)</script>', page, re.S)
        self.assertEqual(len(scripts), 1)
        self.assertEqual(json.loads(scripts[0]), json.loads(self.read("schema.json")))
        self.assertNotIn("stale", page)
        self.assertLess(page.index("application/ld+json"), page.index("</head>"))
        draft = self.read("draft.html")
        self.assertEqual(page[page.index("<body>"):], draft[draft.index("<body>"):])

    def test_page_md(self):
        self.package()
        md = self.read("page.md")
        self.assertTrue(md.startswith("---\ntitle: "))
        self.assertIn("\n# Piano Tuning in Marlow Fen\n", md)
        self.assertIn("\n## How much does piano tuning cost?\n", md)
        self.assertIn("\n### Do you tune digital pianos?\n", md)
        self.assertIn("[contact page](https://www.example.com/contact/)", md)
        self.assertIn("- Upright pianos", md)
        self.assertIn("1. Call or use", md)
        self.assertIn("**Marlow Fen**", md)
        self.assertIn("*we do not*", md)
        self.assertIn("| Service | Price |", md)
        self.assertIn("![A technician tuning an upright piano](https://www.example.com/img/tuning.jpg)", md)
        self.assertNotRegex(md, r"</?[a-zA-Z][^>]*>")
        self.assertNotIn("Hidden promo", md)
        self.assertNotIn("Footer text", md)
        self.assertNotIn("\n\n\n", md)

    def test_schema_and_meta(self):
        self.package()
        self.assertEqual(json.loads(self.read("schema.jsonld")), json.loads(self.read("schema.json")))
        meta = json.loads(self.read("meta.json"))
        self.assertEqual(meta["slug"], "piano-tuning")
        self.assertEqual(meta["canonical"], "https://www.example.com/piano-tuning/")
        self.assertEqual(meta["h1"], "Piano Tuning in Marlow Fen")
        self.assertEqual(meta["og:url"], meta["canonical"])
        self.assertEqual(meta["og:type"], "website")
        self.assertTrue(meta["word_count"] > 50)

    def test_llms_line(self):
        self.package()
        meta = json.loads(self.read("meta.json"))
        expected = "- [%s](https://www.example.com/piano-tuning.md): %s\n" % (meta["title"], meta["description"])
        self.assertEqual(self.read("llms-line.txt"), expected)

    def test_llms_line_for_home(self):
        with open(os.path.join(self.out, "brief.json"), encoding="utf-8") as fh:
            brief = json.load(fh)
        brief["url_path"] = "/"
        with open(os.path.join(self.out, "brief.json"), "w", encoding="utf-8") as fh:
            json.dump(brief, fh)
        self.package()
        self.assertIn("(https://www.example.com/index.md)", self.read("llms-line.txt"))

    def test_links_csv(self):
        self.package()
        with open(os.path.join(self.out, "links.csv"), encoding="utf-8", newline="") as fh:
            rows = list(csv.reader(fh))
        self.assertEqual(rows[0], ["direction", "source", "target", "anchor", "sentence", "new_sentence"])
        self.assertEqual([r[0] for r in rows[1:]], ["outgoing", "outgoing", "incoming"])
        self.assertEqual(rows[1][1], "/piano-tuning/")
        self.assertEqual(rows[3][1], "/about/")
        self.assertIn('<a href="/piano-tuning/">', rows[3][5])

    def test_qa_report_rounds_in_order(self):
        self.package()
        rep = self.read("qa-report.md")
        self.assertIn("2 rounds. Round 1: 2 fails. Round 2: 0 fails. Final: PASS.", rep)
        i1, i2 = rep.index("## Round 1: FAIL"), rep.index("## Round 2: PASS")
        self.assertLess(i1, i2)
        sec1 = rep[i1:i2]
        self.assertLess(sec1.index("| answer_first | fail"), sec1.index("| title_length | pass"))
        self.assertEqual(rep.count("## Round"), 2)

    def test_check_file(self):
        self.package()
        chk = self.read("CHECK-BEFORE-PUBLISHING.md")
        for s in ("## Claims left out (not in the facts file)", "## QA warnings",
                  "## Research limits", "## Edits to make on other pages"):
            self.assertIn(s, chk)
        self.assertIn("Same-day tuning", chk)
        self.assertIn("Free quote over the phone", chk)
        self.assertIn("Booking section", chk)
        self.assertIn("internal_links", chk)
        self.assertIn("No search volume data", chk)
        self.assertIn("WebSearch", chk)
        self.assertIn('<a href="/piano-tuning/">piano tuning</a>', chk)

    def test_empty_sections_say_none(self):
        for name, val in (("to-check.json", []), ("links.json", {"outgoing": [], "incoming": []})):
            with open(os.path.join(self.out, name), "w", encoding="utf-8") as fh:
                json.dump(val, fh)
        self.package()
        self.assertGreaterEqual(self.read("CHECK-BEFORE-PUBLISHING.md").count("None."), 2)

    def test_no_absolute_paths(self):
        r = self.package()
        blobs = [r.stdout] + [self.read(n) for n in OUTPUTS]
        for b in blobs:
            self.assertNotIn("/Users", b)
            self.assertNotIn(self.tmp, b)


if __name__ == "__main__":
    unittest.main()
