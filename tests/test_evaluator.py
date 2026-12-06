import unittest
from datetime import datetime, timezone

import _helpers  # noqa: F401
from _helpers import POLICY, mk, run
from voiceguard.evaluator import evaluate_batch


class TestEvaluator(unittest.TestCase):
    def test_empty_batch(self):
        r = run([])
        self.assertEqual((r["total_calls"], r["evaluated_calls"], r["failed_calls"]), (0, 0, 0))
        self.assertTrue(r["invariants_ok"])

    def test_statuses(self):
        r = run([mk("P", [("agent", "Hello")]), mk("F", [("agent", "I guarantee returns.")]),
                 mk("E", [])])
        self.assertEqual([c["status"] for c in r["calls"]], ["PASS", "FLAGGED", "ERROR"])
        self.assertIsNone(r["calls"][0]["max_severity"])
        self.assertEqual(r["calls"][1]["max_severity"], "HIGH")
        self.assertEqual(r["calls"][2]["error"]["code"], "EMPTY_TRANSCRIPT")

    def test_invalid_input_never_pass(self):
        bad = [{}, [], "x", None, 5, {"call_id": "a"}, mk("T", [("agent", "x")], ts="bad"),
               mk("E", [("agent", " ")])]
        r = run(bad)
        self.assertTrue(all(c["status"] == "ERROR" for c in r["calls"]))
        self.assertEqual(r["passed_calls"], 0)
        self.assertEqual(r["failed_calls"], len(bad))
        self.assertTrue(r["invariants_ok"])

    def test_malformed_record_among_valid(self):
        r = run([mk("A", [("agent", "hi")]), {"oops": 1}, mk("B", [("agent", "We will sue you.")])])
        self.assertEqual([c["status"] for c in r["calls"]], ["PASS", "ERROR", "FLAGGED"])
        self.assertEqual(r["total_calls"], r["evaluated_calls"] + r["failed_calls"])

    def test_duplicates_do_not_overwrite(self):
        r = run([mk("D", [("agent", "I guarantee returns.")]), mk("D", [("agent", "hello")])])
        self.assertEqual([c["status"] for c in r["calls"]], ["FLAGGED", "ERROR"])
        self.assertEqual(r["calls"][1]["error"]["code"], "DUPLICATE_CALL_ID")

    def test_internal_failure_becomes_error_not_pass(self):
        class Boom:
            rule_id, category, severity, speakers = "BOOM", "x", "LOW", ("agent",)
            def matches(self, *a):
                raise RuntimeError("secret transcript text")
        pol = type(POLICY)(version="t", rules=[Boom()], fingerprint="f")
        r = evaluate_batch([mk("A", [("agent", "hello")])], pol)
        self.assertEqual(r["calls"][0]["status"], "ERROR")
        self.assertEqual(r["calls"][0]["error"]["code"], "INTERNAL_ERROR")
        self.assertNotIn("secret", str(r))

    def test_deterministic_run_id_and_results(self):
        data = [mk("A", [("agent", "I guarantee returns.")])]
        t = datetime(2026, 1, 1, tzinfo=timezone.utc)
        self.assertEqual(evaluate_batch(data, POLICY, now=t), evaluate_batch(data, POLICY, now=t))
        other = [mk("A", [("agent", "hello")])]
        self.assertNotEqual(evaluate_batch(data, POLICY)["run_id"], evaluate_batch(other, POLICY)["run_id"])

    def test_findings_ordered_by_rule_id(self):
        r = run([mk("A", [("agent", "I have approved your loan."), ("agent", "We will sue you."),
                          ("agent", "I guarantee returns.")])])
        ids = [f["rule_id"] for f in r["calls"][0]["findings"]]
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(r["calls"][0]["max_severity"], "HIGH")

    def test_error_messages_contain_no_transcript_text(self):
        secret = "TOPSECRETWORDS"
        r = run([mk("A", [("robot", secret)]), mk("B", [("agent", secret)], ts="bad")])
        self.assertNotIn(secret, str(r))

    def test_stress_deterministic_synthetic(self):
        from voiceguard.benchmark import synth
        data = synth(1000)
        a, b = evaluate_batch(data, POLICY), evaluate_batch(synth(1000), POLICY)
        self.assertEqual(a["run_id"], b["run_id"])
        self.assertEqual(a["findings_count"], b["findings_count"])
        self.assertEqual(a["failed_calls"], 0)
        self.assertTrue(a["invariants_ok"])
        self.assertGreater(a["flagged_calls"], 0)


if __name__ == "__main__":
    unittest.main()
