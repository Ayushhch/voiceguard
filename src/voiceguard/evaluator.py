"""Orchestrates ingestion -> normalization -> policy -> aggregation -> invariants."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from . import __version__
from .ingestion import parse_calls
from .invariants import check_report
from .models import STATUS_ERROR, STATUS_FLAGGED, STATUS_PASS, SEVERITIES
from .normalizer import normalize_call
from .policy_engine import Policy, evaluate_call, max_severity


def _error_entry(rec_index, call_id, agent_id, code, message) -> Dict[str, Any]:
    return {"input_index": rec_index, "call_id": call_id, "agent_id": agent_id,
            "status": STATUS_ERROR, "max_severity": None, "findings": [],
            "error": {"code": code, "message": message}}


def _evaluate_record(rec, policy: Policy) -> Dict[str, Any]:
    if rec.error is not None:
        return _error_entry(rec.index, rec.call_id, rec.agent_id,
                            rec.error.code, rec.error.message)
    try:
        call = normalize_call(rec.call)
        if not call.utterances:
            return _error_entry(rec.index, call.call_id, call.agent_id, "NO_EVALUABLE_CONTENT",
                                "transcript contains only empty segments")
        findings = evaluate_call(call, policy)
    except Exception as exc:  # internal failure must never become a clean PASS
        return _error_entry(rec.index, rec.call_id, rec.agent_id, "INTERNAL_ERROR",
                            f"evaluation failed ({type(exc).__name__})")
    return {"input_index": rec.index, "call_id": call.call_id, "agent_id": call.agent_id,
            "status": STATUS_FLAGGED if findings else STATUS_PASS,
            "max_severity": max_severity(findings),
            "findings": [f.to_dict() for f in findings], "error": None}


def _run_id(raw_calls: List[Any], policy: Policy) -> str:
    try:
        blob = json.dumps(raw_calls, sort_keys=True, default=str, ensure_ascii=True)
    except (TypeError, ValueError, RecursionError):
        blob = repr(len(raw_calls))
    digest = hashlib.sha256((blob + policy.fingerprint).encode()).hexdigest()
    return "RUN-" + digest[:12].upper()


def evaluate_batch(raw_calls: List[Any], policy: Policy,
                   now: Optional[datetime] = None) -> Dict[str, Any]:
    """Evaluate a list of raw call records. Deterministic except ``generated_at``."""
    records = parse_calls(raw_calls)
    calls = [_evaluate_record(r, policy) for r in records]
    by_rule: Dict[str, int] = {}
    by_sev = {s: 0 for s in SEVERITIES}
    n_find = 0
    for c in calls:
        for f in c["findings"]:
            by_rule[f["rule_id"]] = by_rule.get(f["rule_id"], 0) + 1
            by_sev[f["severity"]] += 1
            n_find += 1
    n_pass = sum(c["status"] == STATUS_PASS for c in calls)
    n_flag = sum(c["status"] == STATUS_FLAGGED for c in calls)
    n_err = sum(c["status"] == STATUS_ERROR for c in calls)
    report: Dict[str, Any] = {
        "run_id": _run_id(raw_calls, policy),
        "generated_at": (now or datetime.now(timezone.utc)).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tool_version": __version__,
        "policy_version": f"{policy.version}+{policy.fingerprint}",
        "total_calls": len(raw_calls),
        "evaluated_calls": n_pass + n_flag,
        "failed_calls": n_err,
        "passed_calls": n_pass,
        "flagged_calls": n_flag,
        "findings_count": n_find,
        "findings_by_rule": dict(sorted(by_rule.items())),
        "findings_by_severity": by_sev,
        "calls": calls,
    }
    violations = check_report(report, policy.rule_ids, len(raw_calls))
    report["invariant_violations"] = violations
    report["invariants_ok"] = not violations
    return report
