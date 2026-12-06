import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import _helpers  # noqa: F401
from _helpers import mk, run
from voiceguard.cli import main
from voiceguard.reporter import render_summary, write_report

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
REQUIRED_TOP = {"run_id", "generated_at", "policy_version", "total_calls", "evaluated_calls",
                "failed_calls", "flagged_calls", "passed_calls", "findings_count", "calls",
                "invariant_violations", "invariants_ok"}
REQUIRED_FINDING = {"call_id", "rule_id", "category", "severity", "evidence", "explanation"}


def cli(args):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = main(args)
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()


class TestReporterAndCLI(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.inp = os.path.join(self.tmp.name, "in.json")
        with open(self.inp, "w") as fh:
            json.dump({"calls": [mk("A", [("agent", "I guarantee TOPSECRET returns.")]),
                                 mk("B", [("agent", "hi")]), {"bad": 1}]}, fh)

    def test_output_json_schema_and_parent_dir_created(self):
        out = os.path.join(self.tmp.name, "nested", "deeper", "r.json")
        code, stdout, _ = cli(["--input", self.inp, "--output", out])
        self.assertEqual(code, 0)
        with open(out, encoding="utf-8") as fh:
            rep = json.load(fh)
        self.assertTrue(REQUIRED_TOP <= set(rep))
        for c in rep["calls"]:
            self.assertIn(c["status"], ("PASS", "FLAGGED", "ERROR"))
            for f in c["findings"]:
                self.assertTrue(REQUIRED_FINDING <= set(f))
        self.assertEqual(rep["calls"][2]["status"], "ERROR")
        self.assertIn("Calls received : 3", stdout)

    def test_terminal_summary_does_not_print_transcript_text(self):
        _, stdout, stderr = cli(["--input", self.inp, "--output", os.path.join(self.tmp.name, "r.json")])
        self.assertNotIn("TOPSECRET", stdout + stderr)

    def test_exit_codes(self):
        out = os.path.join(self.tmp.name, "r.json")
        self.assertEqual(cli(["--input", self.inp, "--output", out])[0], 0)
        self.assertEqual(cli(["--input", self.inp, "--output", out, "--fail-on-findings"])[0], 4)
        code, _, err = cli(["--input", "/no/such.json", "--output", out])
        self.assertEqual(code, 1)
        self.assertIn("error", err)
        self.assertEqual(cli([])[0], 2)
        bad_policy = os.path.join(self.tmp.name, "p.json")
        with open(bad_policy, "w") as fh:
            fh.write('{"rules": {"NOPE": {}}}')
        self.assertEqual(cli(["--input", self.inp, "--output", out, "--policy", bad_policy])[0], 1)

    def test_malformed_top_level_input_clear_error(self):
        bad = os.path.join(self.tmp.name, "bad.json")
        with open(bad, "w") as fh:
            json.dump({"calls": "nope"}, fh)
        code, _, err = cli(["--input", bad, "--output", os.path.join(self.tmp.name, "r.json")])
        self.assertEqual(code, 1)
        self.assertIn("'calls' must be an array", err)

    def test_summary_shows_violations(self):
        rep = run([mk("A", [("agent", "hi")])])
        self.assertIn("all checks passed", render_summary(rep))
        rep["invariants_ok"], rep["invariant_violations"] = False, ["INV9: test"]
        self.assertIn("VIOLATIONS", render_summary(rep))

    def test_write_report_unicode_and_atomic(self):
        p = os.path.join(self.tmp.name, "u.json")
        write_report({"x": "\u0928\u092e\u0938\u094d\u0924\u0947"}, p)
        with open(p, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["x"], "\u0928\u092e\u0938\u094d\u0924\u0947")
        self.assertEqual([f for f in os.listdir(self.tmp.name) if f.endswith(".tmp")], [])

    def test_documented_one_command_run(self):
        proc = subprocess.run([sys.executable, "run.py"], cwd=ROOT, capture_output=True, text=True, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("all checks passed", proc.stdout)


if __name__ == "__main__":
    unittest.main()
