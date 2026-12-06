import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src"))

from voiceguard.evaluator import evaluate_batch  # noqa: E402
from voiceguard.models import RawCall  # noqa: E402
from voiceguard.normalizer import normalize_call  # noqa: E402
from voiceguard.policy_engine import build_policy, evaluate_call  # noqa: E402

POLICY = build_policy(None)
FIXED_NOW = None


def mk(call_id="C1", turns=(), agent="A1", ts="2026-12-06T10:00:00Z", **extra):
    d = {"call_id": call_id, "agent_id": agent, "timestamp": ts,
         "transcript": [{"speaker": s, "text": t} for s, t in turns]}
    d.update(extra)
    return d


def findings_for(turns, metadata=None):
    raw = RawCall(index=0, call_id="C1", agent_id="A1", timestamp="2026-12-06T10:00:00Z",
                  transcript=list(turns), metadata=metadata or {})
    return evaluate_call(normalize_call(raw), POLICY)


def rule_ids(turns, metadata=None):
    return [f.rule_id for f in findings_for(turns, metadata)]


def run(calls):
    return evaluate_batch(calls, POLICY)
