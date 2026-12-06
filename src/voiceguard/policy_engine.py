"""Configurable policy engine. Rules live in rules.py; this module only loads
configuration and applies rules to normalized calls."""
from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from typing import Any, Dict, List

from .models import Finding, NormalizedCall, SEVERITY_RANK
from .normalizer import normalize_text
from .rules import REGISTRY, CallContext, Rule

_CLAUSE_SPLIT = re.compile(r"(?<=[.!?;])\s+|\s*,?\s+\b(?:but|however)\b,?\s+", re.IGNORECASE)
MAX_EVIDENCE_CHARS = 200


class PolicyConfigError(Exception):
    pass


@dataclass
class Policy:
    version: str
    rules: List[Rule]
    fingerprint: str

    @property
    def rule_ids(self) -> List[str]:
        return [r.rule_id for r in self.rules]


def build_policy(config: Dict[str, Any] | None = None) -> Policy:
    """config = {"version": str, "rules": {RULE_ID: {enabled, severity, extra_patterns}}}.
    With no config every built-in rule is enabled at its default severity."""
    if config is None:
        config = {}
    if not isinstance(config, dict):
        raise PolicyConfigError("policy config must be a JSON object")
    rules_cfg = config.get("rules", {})
    if not isinstance(rules_cfg, dict):
        raise PolicyConfigError("'rules' must be an object")
    unknown = sorted(set(rules_cfg) - set(REGISTRY))
    if unknown:
        raise PolicyConfigError("unknown rule id(s): " + ", ".join(unknown))
    rules: List[Rule] = []
    for rule_id in sorted(REGISTRY):
        cfg = rules_cfg.get(rule_id, {})
        if not isinstance(cfg, dict):
            raise PolicyConfigError(f"config for {rule_id} must be an object")
        if not cfg.get("enabled", True):
            continue
        extra = cfg.get("extra_patterns", [])
        if not isinstance(extra, list) or not all(isinstance(p, str) for p in extra):
            raise PolicyConfigError(f"extra_patterns for {rule_id} must be a list of strings")
        try:
            rules.append(REGISTRY[rule_id](severity=cfg.get("severity"), extra_patterns=extra))
        except (ValueError, re.error) as exc:
            raise PolicyConfigError(f"invalid config for {rule_id}: {exc}") from None
    version = str(config.get("version", "builtin"))
    canon = json.dumps([version] + [(r.rule_id, r.severity, [p.pattern for p in r._patterns])
                                    for r in rules], sort_keys=True)
    return Policy(version=version, rules=rules,
                  fingerprint=hashlib.sha256(canon.encode()).hexdigest()[:12])


def load_policy(path: str | None) -> Policy:
    if path is None:
        return build_policy(None)
    try:
        with open(path, "r", encoding="utf-8") as fh:
            return build_policy(json.load(fh))
    except OSError as exc:
        raise PolicyConfigError(f"cannot read policy file ({type(exc).__name__})") from None
    except json.JSONDecodeError:
        raise PolicyConfigError("policy file is not valid JSON") from None


def split_clauses(text: str) -> List[str]:
    return [c.strip() for c in _CLAUSE_SPLIT.split(text) if c and c.strip()]


def _snippet(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= MAX_EVIDENCE_CHARS else text[:MAX_EVIDENCE_CHARS - 1] + "\u2026"


def build_context(call: NormalizedCall) -> CallContext:
    parts = [u.normalized for u in call.utterances if u.speaker == "system"]
    confirmed = call.metadata.get("confirmed_actions")
    if isinstance(confirmed, list):
        parts.extend(normalize_text(c) for c in confirmed if isinstance(c, str))
    return CallContext(system_evidence=" ".join(parts))


def evaluate_call(call: NormalizedCall, policy: Policy) -> List[Finding]:
    """At most one finding per (rule, utterance): the first matching clause."""
    ctx = build_context(call)
    findings: List[Finding] = []
    for utt in call.utterances:
        clauses = [(c, normalize_text(c)) for c in split_clauses(utt.text)]
        for rule in policy.rules:
            if utt.speaker not in rule.speakers:
                continue
            for raw, norm in clauses:
                if norm and rule.matches(norm, raw, ctx):
                    findings.append(Finding(
                        call_id=call.call_id, rule_id=rule.rule_id, category=rule.category,
                        severity=rule.severity, evidence=_snippet(raw),
                        explanation=rule.explanation, segment_index=utt.index))
                    break
    findings.sort(key=lambda f: (f.rule_id, f.segment_index))
    return findings


def max_severity(findings: List[Finding]) -> str | None:
    return max((f.severity for f in findings), key=SEVERITY_RANK.get, default=None)
