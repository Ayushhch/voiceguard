"""Shared data models and constants (standard library only)."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

SEVERITIES = ("LOW", "MEDIUM", "HIGH", "CRITICAL")  # ascending order
SEVERITY_RANK = {s: i for i, s in enumerate(SEVERITIES)}

STATUS_PASS = "PASS"
STATUS_FLAGGED = "FLAGGED"
STATUS_ERROR = "ERROR"
STATUSES = (STATUS_PASS, STATUS_FLAGGED, STATUS_ERROR)

SUPPORTED_SPEAKERS = ("agent", "customer", "system")


@dataclass(frozen=True)
class InputError:
    """A non-sensitive, structured description of why a record was rejected."""
    code: str
    message: str


@dataclass
class RawCall:
    """A schema-valid call, before normalization."""
    index: int
    call_id: str
    agent_id: str
    timestamp: str
    transcript: List[Tuple[str, str]]  # (speaker, text) exactly as supplied
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ParsedRecord:
    """Result of ingesting one input record: exactly one of call / error is set."""
    index: int
    call: Optional[RawCall] = None
    error: Optional[InputError] = None
    call_id: Optional[str] = None
    agent_id: Optional[str] = None


@dataclass(frozen=True)
class Utterance:
    index: int          # position in the ORIGINAL transcript
    speaker: str        # lowercase
    text: str           # original text, trimmed (used as evidence)
    normalized: str     # matching representation


@dataclass
class NormalizedCall:
    index: int
    call_id: str
    agent_id: str
    timestamp: str
    utterances: List[Utterance]
    metadata: Dict[str, Any]
    ignored_segments: int = 0


@dataclass(frozen=True)
class Finding:
    call_id: str
    rule_id: str
    category: str
    severity: str
    evidence: str
    explanation: str
    segment_index: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "call_id": self.call_id,
            "rule_id": self.rule_id,
            "category": self.category,
            "severity": self.severity,
            "segment_index": self.segment_index,
            "evidence": self.evidence,
            "explanation": self.explanation,
        }
