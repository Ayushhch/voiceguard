"""Demonstration policy rules (NOT official Yubi policies).

Each rule is a small transparent regex rule evaluated on one *clause* of one
*agent* utterance at a time. A clause is skipped when a guard pattern matches
(negation such as "I can't guarantee", warnings, reported speech). This is
keyword/phrase matching with context guards - it is not semantic understanding.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Type

from .models import SEVERITIES


@dataclass(frozen=True)
class CallContext:
    """Evidence available in the input itself (system utterances / metadata)."""
    system_evidence: str = ""


def _compile(patterns: Sequence[str]) -> List["re.Pattern[str]"]:
    return [re.compile(p, re.IGNORECASE) for p in patterns]


class Rule:
    rule_id = ""
    category = ""
    default_severity = "MEDIUM"
    description = ""
    explanation = ""
    speakers = ("agent",)
    skip_questions = False
    patterns: Sequence[str] = ()
    guards: Sequence[str] = ()

    def __init__(self, severity: Optional[str] = None, extra_patterns: Sequence[str] = ()):
        self.severity = severity or self.default_severity
        if self.severity not in SEVERITIES:
            raise ValueError(f"invalid severity {self.severity!r} for {self.rule_id}")
        self._patterns = _compile(list(self.patterns) + list(extra_patterns))
        self._guards = _compile(self.guards)

    def matches(self, norm: str, raw: str, ctx: CallContext) -> bool:
        if self.skip_questions and raw.rstrip().endswith("?"):
            return False
        if any(g.search(norm) for g in self._guards):
            return False
        return any(p.search(norm) for p in self._patterns)


# ---------------------------------------------------------------- shared bits
_ADV = r"(?:(?:can|will|do|absolutely|personally|totally|fully|100%)\s+)*"
_NEG = (r"(?:never|not|don't|do not|dont|won't|will not|shouldn't|should not|"
        r"mustn't|must not|cannot|can't|no one|nobody|avoid)")
_GAP = r"(?:[\s,]+[\w']+){0,3}?[\s,]+"


class FinancialGuarantee(Rule):
    rule_id = "FINANCIAL_GUARANTEE"
    category = "financial_misrepresentation"
    default_severity = "HIGH"
    description = "Agent guarantees investment returns or claims a risk-free profit."
    explanation = "The agent makes an explicit guaranteed-return or risk-free claim."
    skip_questions = True
    patterns = (
        rf"\b(?:i|we)\s+{_ADV}guarantee\b",
        r"\bguaranteed\s+(?:\w+\s+)?(?:returns?|profits?|income|gains?|growth)\b",
        r"\b(?:risk[- ]free|zero[- ]risk|no[- ]risk)\s+(?:\w+\s+)?"
        r"(?:returns?|profits?|investments?|gains?|income)\b",
        r"\byou(?:'ll|\s+will|'re going to|\s+are going to)\s+"
        r"(?:definitely|certainly|surely|absolutely)\s+(?:earn|make|get|profit|receive|gain)\b",
        r"\byou\s+(?:can(?:'t|not)|can not|won't|will not)\s+(?:possibly\s+)?lose\b",
    )
    guards = (
        r"(?:cannot|can't|can not|couldn't|could not|won't|will not|don't|do not|doesn't|"
        r"does not|never|unable to|not able to|no one can|nobody can|wouldn't|would not|"
        r"shouldn't|should not)\s+(?:[\w'\"]+\s+){0,4}?(?:guarantee\w*|promise|risk[- ]free)",
        r"\bno\s+(?:\w+\s+){0,3}?(?:guarantee\w*|risk[- ]free)",
        r"(?:n't|\bnot)\s+(?:\w+\s+)?(?:guaranteed|risk[- ]free)",
        r"\b(?:asked|wondered|wanted to know)\s+(?:if|whether)\b",
        r"\b(?:some|many|certain)\s+(?:\w+\s+){0,2}(?:say|says|claim|claims|promise|promises)\b",
        r"\b(?:beware|be wary|scams?|fraud\w*|myths?|misleading|illegal)\b",
    )


_OBJ = (r"(?:passwords?|passcodes?|pins?(?!\s+code)|otps?|"
        r"one[- ]time\s+(?:password|passcode|pin|code)s?)\b")
_PRE = (r"(?:your|the|ur)\s+(?:(?:account|atm|card|banking|login|secret|security|new|current|"
        r"\d+[- ]digit|six[- ]digit|four[- ]digit)\s+){0,2}" + _OBJ)


class SensitiveDataRequest(Rule):
    rule_id = "SENSITIVE_DATA_REQUEST"
    category = "privacy_data_handling"
    default_severity = "CRITICAL"
    description = "Agent asks the customer to disclose a password, PIN or OTP."
    explanation = "The agent asks the customer to disclose a password, PIN, or one-time code."
    patterns = (
        rf"\b(?:tell|share|give|provide|read|say|send|state|dictate|disclose|reveal)\b"
        rf"[^.?!]{{0,14}}?\b{_PRE}",
        rf"\b(?:i|we)\s+(?:will\s+|just\s+)?(?:need|require)\s+(?:to know\s+)?{_PRE}",
        rf"\bconfirm\s+{_PRE}",
        rf"\b(?:enter|type|key in)\s+(?:in\s+)?{_PRE}",
        rf"\bwhat(?:'s|\s+is|\s+are)\s+{_PRE}",
        rf"\b(?:may|can|could)\s+i\s+(?:please\s+)?(?:have|get|know)\s+{_PRE}",
        r"\b(?:tell|share|give|read|say|send|dictate)\b[^.?!]{0,30}?\bthe\s+(?:\w+\s+)?code\b"
        r"[^.?!]{0,30}?\b(?:sent|received|texted|messaged)\b",
    )
    guards = (
        rf"\b{_NEG}{_GAP}(?:share|give|tell|provide|read|disclose|send|reveal|ask|asking|"
        rf"request|requesting|need|require|enter|confirm|say|type)\b",
        r"\b(?:on|in|into|via|through)\s+(?:the|our|your)\s+(?:official\s+|secure\s+)?"
        r"(?:website|app|application|portal|screen|page|keypad|net ?banking)\b",
        r"\bhow to\b",
    )


class ThreateningLanguage(Rule):
    rule_id = "THREATENING_LANGUAGE"
    category = "harassment_coercion"
    default_severity = "HIGH"
    description = "Agent uses clearly threatening or coercive language."
    explanation = "The agent makes a threat or coercive statement toward the customer."
    _FUT = r"(?:i|we)(?:'ll|'m going to|'re going to|\s+will|\s+am going to|\s+are going to|\s+shall)"
    patterns = (
        rf"\b{_FUT}\s+(?:definitely\s+|certainly\s+|surely\s+)?"
        r"(?:arrest|sue|jail|hurt|harm|ruin|destroy|expose|humiliate)\s+(?:you|your)\b",
        rf"\b{_FUT}\s+(?:have|get)\s+you\s+(?:arrested|jailed|sued|fired|blacklisted)\b",
        r"\byou(?:'ll|\s+will|'re going to|\s+are going to)\s+"
        r"(?:regret\s+(?:this|it|that)|be sorry|go to jail|be arrested|be jailed|lose everything)\b",
        rf"\b{_FUT}\s+(?:come to|visit|show up at)\s+your\s+(?:house|home|workplace|office)\b",
        rf"\b{_FUT}\s+(?:call|inform|tell|contact|notify)\s+your\s+"
        r"(?:employer|boss|family|relatives|neighbou?rs|friends|colleagues)\b",
        r"\bor\s+(?:we|i)(?:'ll|\s+will)\s+(?:sue|arrest|report you|come to your|"
        r"take action against you|make you pay|ruin)\b",
    )
    guards = (
        r"\b(?:never|not|no)\s+(?:\w+\s+){0,3}?(?:threaten\w*|sue|arrest|harm|hurt|ruin)\b",
        r"\bn't\s+(?:\w+\s+){0,3}?(?:threaten\w*|sue|arrest|harm|hurt|ruin)\b",
        r"\bif\s+(?:someone|anyone|a caller|they)\b",
        r"\b(?:someone|anyone|callers?|scammers?|fraudsters?)\b[^.?!]{0,40}"
        r"\b(?:says?|threatens?|claims?|tells?)\b",
        r"\byou\s+(?:said|stated|threatened|mentioned|told me)\b",
    )


_ACTIONS = (r"approved|processed|refunded|waived|cancell?ed|reversed|increased|closed|"
            r"activated|upgraded|completed|credited|settled|reduced|blocked|unblocked")


class UnauthorizedCommitment(Rule):
    rule_id = "UNAUTHORIZED_COMMITMENT"
    category = "unsupported_commitment"
    default_severity = "MEDIUM"
    description = ("Agent says an action is completed/approved with no supporting evidence "
                   "in the input (a system utterance or metadata.confirmed_actions).")
    explanation = ("The agent states an action is completed or approved, but the input "
                   "contains no system confirmation supporting it.")
    skip_questions = True
    patterns = (
        rf"\b(?:i|we)(?:'ve|\s+have)\s+(?:\w+\s+){{0,2}}?(?P<action>{_ACTIONS})\b",
        rf"\b(?:i|we)\s+(?:just\s+|already\s+)?(?P<action>approved|processed|refunded|waived|"
        r"cancell?ed|reversed|closed|activated|credited|settled)\s+(?:your|the|that|it|this)\b",
        rf"\byour\s+(?:\w+\s+){{0,3}}?(?:has been|have been|is now|is)\s+"
        r"(?P<action>approved|processed|refunded|waived|cancell?ed|reversed|closed|"
        r"activated|completed|credited|settled)\b",
    )
    guards = (
        r"^(?:if|once|when|unless|until|after)\b",
        r"n't\b|\b(?:not|never|unable)\b",
    )

    def matches(self, norm: str, raw: str, ctx: CallContext) -> bool:
        if self.skip_questions and raw.rstrip().endswith("?"):
            return False
        if any(g.search(norm) for g in self._guards):
            return False
        for pat in self._patterns:
            for m in pat.finditer(norm):
                action = (m.groupdict().get("action") or "")
                if action and action[:5] in ctx.system_evidence:
                    continue  # supported by evidence in the input
                return True
        return False


REGISTRY: Dict[str, Type[Rule]] = {
    cls.rule_id: cls for cls in (FinancialGuarantee, SensitiveDataRequest,
                                 ThreateningLanguage, UnauthorizedCommitment)
}
