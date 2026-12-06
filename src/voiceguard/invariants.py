"""Invariant checker. It audits the *finished report*, not the evaluator's
internals, so it can catch bugs in either. Messages never contain transcript text.

Checked (numbers match the specification):
 1 accepted calls have non-empty, unique call_id
 2 every call has exactly one terminal status (PASS/FLAGGED/ERROR)
 3 every finding belongs to its call and has a known rule_id
 4 every finding has a valid severity and non-empty evidence
 5 PASS <=> no findings; FLAGGED <=> >=1 finding
 6 ERROR is never a clean PASS: it carries an error object and no findings
 7 batch totals reconcile: total input = evaluated + rejected
 8 determinism: same input + policy => equivalent results (verify_determinism)
"""
from __future__ import annotations

import copy
from typing import Any, Callable, Dict, Iterable, List

from .models import SEVERITIES, STATUS_ERROR, STATUS_FLAGGED, STATUS_PASS, STATUSES

VARIABLE_KEYS = ("generated_at",)


def check_report(report: Dict[str, Any], known_rule_ids: Iterable[str],
                 total_input: int) -> List[str]:
    known = set(known_rule_ids)
    v: List[str] = []
    calls = report.get("calls")
    if not isinstance(calls, list):
        return ["INV7: report.calls is missing or not a list"]
    seen = set()
    counts = {STATUS_PASS: 0, STATUS_FLAGGED: 0, STATUS_ERROR: 0}
    total_findings = 0
    for pos, c in enumerate(calls):
        status, cid = c.get("status"), c.get("call_id")
        findings = c.get("findings")
        if status not in STATUSES:
            v.append(f"INV2: calls[{pos}] has invalid status {status!r}")
            continue
        counts[status] += 1
        if not isinstance(findings, list):
            v.append(f"INV5: calls[{pos}] findings is not a list")
            continue
        total_findings += len(findings)
        if status in (STATUS_PASS, STATUS_FLAGGED):
            if not isinstance(cid, str) or not cid.strip():
                v.append(f"INV1: calls[{pos}] accepted call has empty call_id")
            elif cid in seen:
                v.append(f"INV1: duplicate accepted call_id {cid!r}")
            else:
                seen.add(cid)
        if status == STATUS_PASS and findings:
            v.append(f"INV5: calls[{pos}] is PASS but has findings")
        if status == STATUS_FLAGGED and not findings:
            v.append(f"INV5: calls[{pos}] is FLAGGED but has no findings")
        if status == STATUS_ERROR:
            if findings:
                v.append(f"INV6: calls[{pos}] is ERROR but carries findings")
            if not c.get("error") or not c["error"].get("code"):
                v.append(f"INV6: calls[{pos}] is ERROR without an error object")
        elif c.get("error"):
            v.append(f"INV6: calls[{pos}] has status {status} but also an error object")
        for f in findings:
            if f.get("call_id") != cid:
                v.append(f"INV3: finding in calls[{pos}] references a different call")
            if f.get("rule_id") not in known:
                v.append(f"INV3: finding in calls[{pos}] has unknown rule_id {f.get('rule_id')!r}")
            if f.get("severity") not in SEVERITIES:
                v.append(f"INV4: finding in calls[{pos}] has invalid severity")
            if not isinstance(f.get("evidence"), str) or not f["evidence"].strip():
                v.append(f"INV4: finding in calls[{pos}] has empty evidence")
    evaluated = counts[STATUS_PASS] + counts[STATUS_FLAGGED]
    if len(calls) != total_input:
        v.append(f"INV7: {len(calls)} call entries for {total_input} input records")
    expected = {"total_calls": total_input, "evaluated_calls": evaluated,
                "failed_calls": counts[STATUS_ERROR], "passed_calls": counts[STATUS_PASS],
                "flagged_calls": counts[STATUS_FLAGGED], "findings_count": total_findings}
    for key, value in expected.items():
        if report.get(key) != value:
            v.append(f"INV7: report.{key}={report.get(key)!r}, recomputed {value!r}")
    if report.get("evaluated_calls", 0) + report.get("failed_calls", 0) != total_input:
        v.append("INV7: evaluated + failed != total input records")
    return v


def comparable(report: Dict[str, Any]) -> Dict[str, Any]:
    """Report minus explicitly variable metadata, for equivalence checks."""
    r = copy.deepcopy(report)
    for k in VARIABLE_KEYS:
        r.pop(k, None)
    return r


def verify_determinism(first: Dict[str, Any], rerun: Callable[[], Dict[str, Any]]) -> List[str]:
    if comparable(first) != comparable(rerun()):
        return ["INV8: re-running identical input and policy produced a different report"]
    return []
