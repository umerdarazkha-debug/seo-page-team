import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SCRIPT = os.path.join(ROOT, "skills", "page-team", "scripts", "links.py")
FIXTURE = os.path.join(HERE, "fixtures", "lp")


def run(*args):
    return subprocess.run([sys.executable, SCRIPT] + list(args),
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          universal_newlines=True)


class LinksTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.project = os.path.join(self.tmp, "lp")
        shutil.copytree(FIXTURE, self.project)
        self.out = os.path.join(self.project, "out", "piano-tuning")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def suggest(self):
        r = run("suggest", "--project", self.project, "--slug", "piano-tuning")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(os.path.join(self.out, "links-candidates.json"), encoding="utf-8") as fh:
            return r, json.load(fh)

    def test_pages_lists_five_with_paths(self):
        r = run("pages", "--project", self.project)
        self.assertEqual(r.returncode, 0, r.stderr)
        pages = json.loads(r.stdout)
        self.assertEqual([p["path"] for p in pages], [
            "/", "/about/", "/blog/what-is-a-pitch-raise/", "/contact/", "/piano-repair/"])
        by = {p["path"]: p for p in pages}
        self.assertEqual(by["/blog/what-is-a-pitch-raise/"]["h1"], "What Is a Pitch Raise?")
        self.assertEqual(by["/about/"]["headings"], ["Who we are", "Our workshop"])
        self.assertTrue(by["/about/"]["words"] > 20)
        self.assertNotIn("ignored", json.dumps(pages))  # script text is not counted

    def test_pages_skips_non_html(self):
        with open(os.path.join(self.project, "site", "notes.txt"), "w") as fh:
            fh.write("hello")
        pages = json.loads(run("pages", "--project", self.project).stdout)
        self.assertEqual(len(pages), 5)

    def test_outgoing_pitch_raise(self):
        _, data = self.suggest()
        self.assertEqual(data["page"], "/piano-tuning/")
        targets = {o["target"]: o for o in data["outgoing"]}
        self.assertIn("/blog/what-is-a-pitch-raise/", targets)
        o = targets["/blog/what-is-a-pitch-raise/"]
        self.assertEqual(o["anchor"].lower(), "pitch raise")
        self.assertIn("pitch raise", o["sentence"])
        self.assertNotIn("/piano-tuning/", targets)
        # the contact page is already linked in the draft
        self.assertNotIn("/contact/", targets)

    def test_incoming_and_already_linking(self):
        _, data = self.suggest()
        inc = {i["source_page"]: i for i in data["incoming"]}
        self.assertIn("/about/", inc)
        self.assertEqual(inc["/about/"]["anchor"], "piano tuning")
        self.assertIn('<a href="/piano-tuning/">piano tuning</a>', inc["/about/"]["new_sentence"])
        self.assertFalse(inc["/about/"]["already_links"])
        self.assertEqual(data["already_linking"], ["/piano-repair/"])
        self.assertNotIn("/piano-repair/", inc)

    def test_brief_only_when_no_draft(self):
        os.remove(os.path.join(self.out, "draft.html"))
        _, data = self.suggest()
        self.assertTrue(data["outgoing"] == [] or all(o.get("from_brief") for o in data["outgoing"]))

    def test_no_absolute_paths_in_output(self):
        r, _ = self.suggest()
        with open(os.path.join(self.out, "links-candidates.json"), encoding="utf-8") as fh:
            text = fh.read()
        for blob in (text, r.stdout, run("pages", "--project", self.project).stdout):
            self.assertNotIn("/Users", blob)
            self.assertNotIn(self.tmp, blob)

    def test_missing_config_and_brief_exit_2(self):
        r = run("pages", "--project", os.path.join(self.tmp, "nope"))
        self.assertEqual(r.returncode, 2)
        os.remove(os.path.join(self.out, "brief.json"))
        r = run("suggest", "--project", self.project, "--slug", "piano-tuning")
        self.assertEqual(r.returncode, 2)
        self.assertTrue(r.stderr)


if __name__ == "__main__":
    unittest.main()
