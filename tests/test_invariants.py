import copy
import unittest

import _helpers  # noqa: F401
from _helpers import POLICY, mk, run
from voiceguard.evaluator import evaluate_batch
from voiceguard.invariants import check_report, comparable, verify_determinism

IDS = POLICY.rule_ids


def good_report():
    return run([mk("A", [("agent", "hello")]), mk("B", [("agent", "I guarantee profits.")]),
                {"call_id": "C"}])


class TestInvariants(unittest.TestCase):
    def test_clean_report_has_no_violations(self):
        r = good_report()
        self.assertEqual(check_report(r, IDS, 3), [])
        self.assertTrue(r["invariants_ok"])

    def mutate(self, fn, expect):
        r = copy.deepcopy(good_report())
        fn(r)
        v = check_report(r, IDS, 3)
        self.assertTrue(any(expect in x for x in v), (expect, v))

    def test_detects_duplicate_accepted_ids(self):
        self.mutate(lambda r: r["calls"][1].update(call_id="A"), "INV1")

    def test_detects_empty_id(self):
        self.mutate(lambda r: r["calls"][0].update(call_id=""), "INV1")

    def test_detects_bad_status(self):
        self.mutate(lambda r: r["calls"][0].update(status="MAYBE"), "INV2")

    def test_detects_finding_for_wrong_call_or_unknown_rule(self):
        self.mutate(lambda r: r["calls"][1]["findings"][0].update(call_id="ZZZ"), "INV3")
        self.mutate(lambda r: r["calls"][1]["findings"][0].update(rule_id="MADE_UP"), "INV3")

    def test_detects_bad_severity_and_empty_evidence(self):
        self.mutate(lambda r: r["calls"][1]["findings"][0].update(severity="MEH"), "INV4")
        self.mutate(lambda r: r["calls"][1]["findings"][0].update(evidence="  "), "INV4")

    def test_pass_flagged_consistency(self):
        self.mutate(lambda r: r["calls"][0].update(findings=r["calls"][1]["findings"]), "INV5")
        self.mutate(lambda r: r["calls"][1].update(findings=[]), "INV5")

    def test_error_never_counted_as_clean_pass(self):
        self.mutate(lambda r: r["calls"][2].update(status="PASS"), "INV")
        self.mutate(lambda r: r["calls"][2].update(error=None), "INV6")

    def test_counts_reconcile(self):
        self.mutate(lambda r: r.update(evaluated_calls=99), "INV7")
        self.mutate(lambda r: r.update(failed_calls=0), "INV7")
        self.mutate(lambda r: r["calls"].pop(), "INV7")
        self.mutate(lambda r: r.update(findings_count=0), "INV7")

    def test_determinism(self):
        data = [mk("A", [("agent", "I guarantee profits.")])]
        first = evaluate_batch(data, POLICY)
        self.assertEqual(verify_determinism(first, lambda: evaluate_batch(data, POLICY)), [])
        other = copy.deepcopy(first)
        other["calls"][0]["status"] = "PASS"
        self.assertTrue(verify_determinism(first, lambda: other))

    def test_generated_at_is_the_only_variable_field(self):
        a, b = good_report(), good_report()
        a["generated_at"], b["generated_at"] = "x", "y"
        self.assertEqual(comparable(a), comparable(b))

    def test_report_without_calls(self):
        self.assertTrue(check_report({}, IDS, 0))


if __name__ == "__main__":
    unittest.main()
