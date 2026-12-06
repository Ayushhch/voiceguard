import json
import os
import tempfile
import unittest

import _helpers  # noqa: F401
from _helpers import mk
from voiceguard.ingestion import IngestionError, load_input, parse_calls, validate_root


class TestIngestion(unittest.TestCase):
    def test_valid_single_and_multiple(self):
        one = parse_calls([mk(turns=[("agent", "hi")])])
        self.assertIsNotNone(one[0].call)
        many = parse_calls([mk("A", [("agent", "hi")]), mk("B", [("customer", "yo")])])
        self.assertEqual([r.call.call_id for r in many], ["A", "B"])

    def test_root_errors(self):
        for bad in ([], {"x": 1}, {"calls": "nope"}, {"calls": {"a": 1}}, "str", 5):
            with self.assertRaises(IngestionError):
                validate_root(bad)

    def test_missing_required_fields(self):
        for field in ("call_id", "agent_id", "timestamp", "transcript"):
            rec = mk(turns=[("agent", "hi")])
            del rec[field]
            r = parse_calls([rec])[0]
            self.assertEqual(r.error.code, "MISSING_FIELD", field)

    def test_malformed_values(self):
        cases = {
            "INVALID_CALL_ID": mk("  ", [("agent", "x")]),
            "INVALID_TIMESTAMP": mk(turns=[("agent", "x")], ts="yesterday"),
            "EMPTY_TRANSCRIPT": mk(turns=[]),
            "INVALID_METADATA": mk(turns=[("agent", "x")], metadata="oops"),
        }
        for code, rec in cases.items():
            self.assertEqual(parse_calls([rec])[0].error.code, code)
        self.assertEqual(parse_calls([mk(turns=[("agent", "x")], ts=None)])[0].error.code,
                         "INVALID_TIMESTAMP")
        self.assertEqual(parse_calls(["not a dict"])[0].error.code, "INVALID_RECORD")
        bad_t = mk(turns=[("agent", "x")])
        bad_t["transcript"] = "text"
        self.assertEqual(parse_calls([bad_t])[0].error.code, "INVALID_TRANSCRIPT")

    def test_malformed_transcript_entries(self):
        for seg in (["agent", "x"], {"speaker": "robot", "text": "x"}, {"speaker": "agent"},
                    {"speaker": "agent", "text": 5}, {"speaker": None, "text": "x"}):
            rec = mk(turns=[("agent", "ok")])
            rec["transcript"].append(seg)
            self.assertEqual(parse_calls([rec])[0].error.code, "INVALID_SEGMENT", seg)

    def test_duplicate_ids_first_wins_not_overwritten(self):
        recs = parse_calls([mk("D", [("agent", "first")]), mk("D", [("agent", "second")])])
        self.assertIsNotNone(recs[0].call)
        self.assertEqual(recs[0].call.transcript[0][1], "first")
        self.assertEqual(recs[1].error.code, "DUPLICATE_CALL_ID")

    def test_invalid_record_does_not_corrupt_batch(self):
        recs = parse_calls([mk("A", [("agent", "x")]), {"call_id": "B"}, mk("C", [("agent", "x")])])
        self.assertEqual([r.error is None for r in recs], [True, False, True])
        self.assertEqual(recs[1].call_id, "B")

    def test_extra_fields_and_timestamp_variants(self):
        rec = mk(turns=[("agent", "x")], surprise={"a": 1})
        self.assertIsNotNone(parse_calls([rec])[0].call)
        for ts in ("2026-12-06T10:00:00Z", "2026-12-06T10:00:00+05:30", "2026-12-06"):
            self.assertIsNotNone(parse_calls([mk(turns=[("agent", "x")], ts=ts)])[0].call, ts)

    def test_load_input_file_errors(self):
        with self.assertRaises(IngestionError):
            load_input("/nonexistent/file.json")
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "bad.json")
            with open(p, "w") as fh:
                fh.write("{not json")
            with self.assertRaises(IngestionError) as cm:
                load_input(p)
            self.assertNotIn("not json", str(cm.exception))
            with open(p, "wb") as fh:
                fh.write(b"\xff\xfe\x00bad")
            with self.assertRaises(IngestionError):
                load_input(p)
            with open(p, "w") as fh:
                json.dump({"calls": []}, fh)
            self.assertEqual(load_input(p), [])


if __name__ == "__main__":
    unittest.main()
