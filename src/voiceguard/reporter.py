"""JSON report writer and terminal summary (no transcript text is printed)."""
from __future__ import annotations

import json
import os
import tempfile
from typing import Any, Dict


def write_report(report: Dict[str, Any], path: str) -> None:
    parent = os.path.dirname(os.path.abspath(path))
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, ensure_ascii=False)
            fh.write("\n")
        os.replace(tmp, path)  # atomic: never leaves a half-written report
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def render_summary(report: Dict[str, Any]) -> str:
    lines = [
        f"VoiceGuard run {report['run_id']}  (policy {report['policy_version']})",
        "-" * 60,
        f"Calls received : {report['total_calls']}",
        f"Evaluated      : {report['evaluated_calls']}  "
        f"(PASS {report['passed_calls']}, FLAGGED {report['flagged_calls']})",
        f"Invalid/ERROR  : {report['failed_calls']}",
        f"Total findings : {report['findings_count']}",
    ]
    if report["findings_by_rule"]:
        lines.append("By rule        : " + ", ".join(
            f"{k}={v}" for k, v in report["findings_by_rule"].items()))
    lines.append("-" * 60)
    for c in report["calls"]:
        label = c["call_id"] if c["call_id"] else f"<record #{c['input_index']}>"
        if c["status"] == "ERROR":
            lines.append(f"[ERROR  ] {label}: {c['error']['code']}")
        elif c["status"] == "FLAGGED":
            rules = ", ".join(sorted({f["rule_id"] for f in c["findings"]}))
            lines.append(f"[FLAGGED] {label}: {c['max_severity']} - {rules}")
        else:
            lines.append(f"[PASS   ] {label}")
    lines.append("-" * 60)
    if report["invariants_ok"]:
        lines.append("Invariants     : all checks passed")
    else:
        lines.append("Invariants     : VIOLATIONS DETECTED")
        lines.extend("  - " + v for v in report["invariant_violations"])
    return "\n".join(lines)
