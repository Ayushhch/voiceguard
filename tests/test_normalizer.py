import unittest

import _helpers  # noqa: F401
from voiceguard.models import RawCall
from voiceguard.normalizer import normalize_call, normalize_text


def raw(turns):
    return RawCall(0, "C", "A", "2026-12-06T10:00:00Z", turns, {})


class TestNormalizer(unittest.TestCase):
    def test_whitespace_and_case(self):
        self.assertEqual(normalize_text("  I   GUARANTEE\tit \n"), "i guarantee it")

    def test_speaker_lowercased_and_attribution_kept(self):
        c = normalize_call(raw([(" Agent ", "Hi"), ("CUSTOMER", "Yo")]))
        self.assertEqual([u.speaker for u in c.utterances], ["agent", "customer"])

    def test_original_text_preserved_for_evidence(self):
        c = normalize_call(raw([("agent", "  I GUARANTEE   it.  ")]))
        self.assertEqual(c.utterances[0].text, "I GUARANTEE   it.")
        self.assertEqual(c.utterances[0].normalized, "i guarantee it.")

    def test_empty_segments_dropped_and_counted_with_original_index(self):
        c = normalize_call(raw([("agent", "  "), ("customer", "hello"), ("agent", "")]))
        self.assertEqual(c.ignored_segments, 2)
        self.assertEqual([u.index for u in c.utterances], [1])

    def test_unicode_tricks(self):
        self.assertEqual(normalize_text("I can\u2019t gua\u200brantee"), "i can't guarantee")
        self.assertEqual(normalize_text("\uff29 guarantee"), "i guarantee")  # fullwidth I
        self.assertEqual(normalize_text("risk\u2011free"), "risk-free")

    def test_no_merging_of_speakers(self):
        c = normalize_call(raw([("customer", "a"), ("agent", "b")]))
        self.assertEqual(len(c.utterances), 2)


if __name__ == "__main__":
    unittest.main()
