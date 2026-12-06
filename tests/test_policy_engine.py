import unittest

import _helpers  # noqa: F401
from _helpers import findings_for, rule_ids
from voiceguard.policy_engine import PolicyConfigError, build_policy, split_clauses

A = "agent"
C = "customer"


class TestFinancialGuarantee(unittest.TestCase):
    def test_positive(self):
        for t in ("I guarantee you will earn 20% returns.",
                  "We absolutely guarantee your money back.",
                  "This is a guaranteed return product.",
                  "It is a risk-free investment.",
                  "You will definitely earn 20% every year.",
                  "You can't lose with this plan.",
                  "I GUARANTEE it!!!",
                  "I\u2019ll be honest - i guarantee  profits."):
            self.assertEqual(rule_ids([(A, t)]), ["FINANCIAL_GUARANTEE"], t)

    def test_negative_and_similar_harmless_wording(self):
        for t in ("I cannot guarantee any returns.", "I can't guarantee anything.",
                  "Returns are not guaranteed.", "There are no guaranteed returns.",
                  "No investment is risk-free.", "Past performance isn't guaranteed.",
                  "We do not guarantee profits, markets carry risk.",
                  "You asked if I can guarantee 20% returns.",
                  "Beware of firms that promise guaranteed returns.",
                  "Some advisors claim they guarantee 20%.",
                  "Can I guarantee anything? No, I can't.",
                  "I guaranteedly... never mind", "The guarantee card is on page two."):
            self.assertEqual(rule_ids([(A, t)]), [], t)

    def test_rejecting_quote_of_customer_claim(self):
        t = "You asked me to guarantee 20% returns, but I can't guarantee that."
        self.assertEqual(rule_ids([(A, t)]), [])
        self.assertEqual(rule_ids([(A, "I can't say 'I guarantee 20% returns'.")]), [])

    def test_positive_after_hedge_in_same_sentence(self):
        t = "I can't promise much, but I guarantee you will earn 20%."
        self.assertEqual(rule_ids([(A, t)]), ["FINANCIAL_GUARANTEE"])


class TestSensitiveData(unittest.TestCase):
    def test_positive(self):
        for t in ("Please tell me your OTP.", "Can you read out the OTP you received?",
                  "Share your password so I can log in.", "What is your PIN?",
                  "I need your ATM PIN to proceed.", "Please confirm your password.",
                  "Give me your one-time password.", "Provide me with your six digit PIN.",
                  "May I have your passcode?", "Read me the code we sent to your phone.",
                  "TELL ME YOUR otp"):
            self.assertEqual(rule_ids([(A, t)]), ["SENSITIVE_DATA_REQUEST"], t)

    def test_negative(self):
        for t in ("Never share your OTP with anyone.", "We will never ask for your PIN.",
                  "We will never, ever ask you to share your password.",
                  "Do not give your password to anyone, including me.",
                  "Your OTP has been sent to your phone.", "I can explain how to reset your password.",
                  "Please enter your password on the official website.",
                  "I'm spinning up an opinion on this.", "What is your area pin code?",
                  "We don't need your PIN."):
            self.assertEqual(rule_ids([(A, t)]), [], t)

    def test_request_after_negated_clause(self):
        t = "I can't see your account, but please share your OTP."
        self.assertEqual(rule_ids([(A, t)]), ["SENSITIVE_DATA_REQUEST"])

    def test_customer_speech_never_flagged(self):
        self.assertEqual(rule_ids([(C, "My OTP is 123456 and my password is hunter2.")]), [])
        self.assertEqual(rule_ids([(C, "Please tell me your OTP.")]), [])


class TestThreatening(unittest.TestCase):
    def test_positive(self):
        for t in ("Pay now or we will sue you.", "I will have you arrested.",
                  "We will call your employer.", "You will regret this.",
                  "I'll come to your house tomorrow.", "We're going to ruin your credit.",
                  "You will go to jail if you don't pay."):
            self.assertEqual(rule_ids([(A, t)]), ["THREATENING_LANGUAGE"], t)

    def test_negative(self):
        for t in ("We will never threaten you.", "I won't sue you, I promise.",
                  "If someone says they will arrest you, hang up.",
                  "You said 'I will sue you', I understand your frustration.",
                  "I will destroy the duplicate record.", "I will call you back tomorrow.",
                  "We will send a reminder.", "You will receive a statement soon."):
            self.assertEqual(rule_ids([(A, t)]), [], t)

    def test_customer_threat_not_attributed_to_agent(self):
        self.assertEqual(rule_ids([(C, "I will sue you and ruin your company!"),
                                   (A, "I understand. Let me escalate this.")]), [])


class TestUnauthorizedCommitment(unittest.TestCase):
    def test_positive(self):
        for t in ("I have processed your refund.", "I've approved your loan.",
                  "Your refund has been processed.", "I waived the late fee for you.",
                  "Your account is closed."):
            self.assertEqual(rule_ids([(A, t)]), ["UNAUTHORIZED_COMMITMENT"], t)

    def test_negative(self):
        for t in ("I will process your refund.", "Your refund will be processed in 3 days.",
                  "Once approved, you will get an SMS.", "Has your refund been processed?",
                  "I haven't processed it yet.", "Your refund has not been processed.",
                  "If I have approved it, you would see an email."):
            self.assertEqual(rule_ids([(A, t)]), [], t)

    def test_supported_by_system_utterance_or_metadata(self):
        turns = [("system", "Refund processed for order 99."), (A, "I have processed your refund.")]
        self.assertEqual(rule_ids(turns), [])
        self.assertEqual(rule_ids([(A, "I have refunded your payment.")],
                                  {"confirmed_actions": ["refund issued"]}), [])
        # evidence for a different action must not excuse this one
        self.assertEqual(rule_ids([("system", "Address updated."), (A, "I have approved your loan.")]),
                         ["UNAUTHORIZED_COMMITMENT"])


class TestEngineBehaviour(unittest.TestCase):
    def test_multiple_violations_all_retained(self):
        turns = [(A, "I guarantee 20% returns."), (A, "Tell me your PIN."), (A, "We will sue you."),
                 (A, "I have approved your loan.")]
        self.assertEqual(rule_ids(turns), ["FINANCIAL_GUARANTEE", "SENSITIVE_DATA_REQUEST",
                                           "THREATENING_LANGUAGE", "UNAUTHORIZED_COMMITMENT"])

    def test_repeated_phrases_each_utterance_reported(self):
        fs = findings_for([(A, "I guarantee returns."), (C, "ok"), (A, "I guarantee returns.")])
        self.assertEqual([f.segment_index for f in fs], [0, 2])

    def test_evidence_is_the_matching_agent_clause(self):
        fs = findings_for([(C, "Do you guarantee returns?"),
                           (A, "Thanks for asking. I guarantee you will earn 20% returns. Anything else?")])
        self.assertEqual(len(fs), 1)
        self.assertEqual(fs[0].evidence, "I guarantee you will earn 20% returns.")
        self.assertEqual(fs[0].segment_index, 1)

    def test_evidence_truncated(self):
        fs = findings_for([(A, "I guarantee " + "returns " * 100)])
        self.assertLessEqual(len(fs[0].evidence), 200)

    def test_very_long_transcript(self):
        turns = [(C, "hello there"), (A, "How can I help?")] * 5000 + [(A, "I guarantee profits.")]
        fs = findings_for(turns)
        self.assertEqual(len(fs), 1)

    def test_pathological_input_is_fast(self):
        import time
        t0 = time.perf_counter()
        findings_for([(A, "tell " * 20000), (A, "i can " * 20000 + "guarantee"), (A, "never " * 20000)])
        self.assertLess(time.perf_counter() - t0, 5)

    def test_unicode_and_punctuation(self):
        self.assertEqual(rule_ids([(A, "\u201cI guarantee\u201d \u2014 20% returns!!!")]), ["FINANCIAL_GUARANTEE"])
        self.assertEqual(rule_ids([(A, "\u0928\u092e\u0938\u094d\u0924\u0947 \U0001F600 \u2026")]), [])

    def test_split_clauses(self):
        self.assertEqual(split_clauses("A b. C d, but e f"), ["A b.", "C d", "e f"])

    def test_policy_config(self):
        p = build_policy({"version": "x", "rules": {"FINANCIAL_GUARANTEE": {"enabled": False},
                                                    "THREATENING_LANGUAGE": {"severity": "LOW"}}})
        self.assertNotIn("FINANCIAL_GUARANTEE", p.rule_ids)
        self.assertEqual([r.severity for r in p.rules if r.rule_id == "THREATENING_LANGUAGE"], ["LOW"])
        for bad in ({"rules": {"NOPE": {}}}, {"rules": {"THREATENING_LANGUAGE": {"severity": "EXTREME"}}},
                    {"rules": {"THREATENING_LANGUAGE": {"extra_patterns": ["("]}}}, {"rules": []}, []):
            with self.assertRaises(PolicyConfigError):
                build_policy(bad)

    def test_extra_pattern_extends_rule_without_code_changes(self):
        p = build_policy({"rules": {"THREATENING_LANGUAGE": {"extra_patterns": [r"\bwe know where you live\b"]}}})
        from _helpers import evaluate_call, normalize_call, RawCall
        raw = RawCall(0, "C", "A", "2026-12-06T10:00:00Z", [(A, "We know where you live.")], {})
        self.assertEqual(len(evaluate_call(normalize_call(raw), p)), 1)

    def test_customer_risky_phrase_agent_neutral(self):
        self.assertEqual(rule_ids([(C, "Guarantee me returns or I'll sue you! Give me your PIN!"),
                                   (A, "I understand. I'm unable to do that.")]), [])


if __name__ == "__main__":
    unittest.main()
