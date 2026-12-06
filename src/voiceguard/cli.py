"""Command line interface.

Exit codes: 0 run completed and all invariants hold (findings do NOT change this);
1 fatal input/policy error; 2 usage error (argparse); 3 invariant violation;
4 findings present and --fail-on-findings was given.
"""
from __future__ import annotations

import argparse
import sys
from typing import List, Optional

from .evaluator import evaluate_batch
from .ingestion import IngestionError, load_input
from .invariants import verify_determinism
from .policy_engine import PolicyConfigError, load_policy
from .reporter import render_summary, write_report


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="voiceguard",
                                description="Audit voice-agent transcripts against safety policies.")
    p.add_argument("--input", required=True, help="path to input JSON ({'calls': [...]})")
    p.add_argument("--output", default="reports/audit.json", help="path for the JSON report")
    p.add_argument("--policy", default=None, help="optional policy config JSON")
    p.add_argument("--skip-determinism-check", action="store_true",
                   help="skip re-running the batch to verify invariant 8")
    p.add_argument("--fail-on-findings", action="store_true",
                   help="exit 4 if any call is FLAGGED")
    return p


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        policy = load_policy(args.policy)
        raw_calls = load_input(args.input)
    except (IngestionError, PolicyConfigError) as exc:
        print(f"voiceguard: error: {exc}", file=sys.stderr)
        return 1
    report = evaluate_batch(raw_calls, policy)
    if not args.skip_determinism_check:
        extra = verify_determinism(report, lambda: evaluate_batch(raw_calls, policy))
        if extra:
            report["invariant_violations"].extend(extra)
            report["invariants_ok"] = False
    try:
        write_report(report, args.output)
    except OSError as exc:
        print(f"voiceguard: error: cannot write report ({type(exc).__name__})", file=sys.stderr)
        return 1
    print(render_summary(report))
    print(f"Report written to {args.output}")
    if not report["invariants_ok"]:
        return 3
    if args.fail_on_findings and report["flagged_calls"]:
        return 4
    return 0


if __name__ == "__main__":
    sys.exit(main())
