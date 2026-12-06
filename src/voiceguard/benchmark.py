"""Local synthetic benchmark. Deterministic data (seeded). Measures only what it
reports; this is NOT evidence of 100,000-call/day production capacity."""
from __future__ import annotations

import argparse
import os
import platform
import random
import sys
import time

from .evaluator import evaluate_batch
from .policy_engine import build_policy

AGENT_SAFE = ["Thank you for calling, how can I help you today?",
              "I understand your concern and I will note it down.",
              "Your request has been logged and a specialist will follow up.",
              "Please do not share your OTP with anyone, including us.",
              "I cannot guarantee any returns, investments carry risk."]
AGENT_BAD = ["I guarantee you will earn 20% returns.",
             "Please tell me your OTP to continue.",
             "Pay now or we will sue you.",
             "I have approved your refund."]
CUSTOMER = ["I want to know about my account.", "Can you guarantee returns?",
            "I am upset about this charge.", "My PIN is not working."]


def synth(n: int, seed: int = 42):
    rng = random.Random(seed)
    calls = []
    for i in range(n):
        turns = []
        for _ in range(rng.randint(3, 8)):
            turns.append({"speaker": "customer", "text": rng.choice(CUSTOMER)})
            pool = AGENT_BAD if rng.random() < 0.08 else AGENT_SAFE
            turns.append({"speaker": "agent", "text": rng.choice(pool)})
        calls.append({"call_id": f"SYN-{i:06d}", "agent_id": f"AGENT-{i % 50:02d}",
                      "timestamp": "2026-12-06T10:00:00Z", "transcript": turns})
    return calls


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="voiceguard.benchmark")
    ap.add_argument("--calls", type=int, default=5000)
    args = ap.parse_args(argv)
    data = synth(args.calls)
    policy = build_policy(None)
    t0 = time.perf_counter()
    report = evaluate_batch(data, policy)
    dt = time.perf_counter() - t0
    segs = sum(len(c["transcript"]) for c in data)
    print(f"python        : {platform.python_version()} ({platform.python_implementation()})")
    print(f"platform      : {platform.platform()}  cpus={os.cpu_count()}")
    print(f"calls         : {args.calls}  (transcript segments: {segs})")
    print(f"elapsed       : {dt:.3f} s (single process, includes invariant check)")
    print(f"throughput    : {args.calls / dt:,.0f} calls/s; {segs / dt:,.0f} segments/s")
    print(f"flagged/errors: {report['flagged_calls']} / {report['failed_calls']}; "
          f"findings={report['findings_count']}; invariants_ok={report['invariants_ok']}")
    try:
        import resource
        peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
        peak_mb = peak / (1024 * 1024) if sys.platform == "darwin" else peak / 1024
        print(f"peak RSS      : {peak_mb:.1f} MB (process-wide, includes the synthetic data)")
    except ImportError:
        print("peak RSS      : not measured on this platform")
    return 0 if report["invariants_ok"] else 3


if __name__ == "__main__":
    sys.exit(main())
