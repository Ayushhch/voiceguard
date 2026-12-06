"""Transcript normalization. Speaker attribution is always preserved.

Rule for empty segments: segments whose text is empty/whitespace are dropped
from evaluation and counted in ``ignored_segments``. If nothing evaluable is
left the evaluator reports the call as ERROR (never as a clean PASS).
"""
from __future__ import annotations

import unicodedata

from .models import NormalizedCall, RawCall, Utterance

_TABLE = {ord(c): None for c in "\u200b\u200c\u200d\u2060\ufeff\u00ad"}  # invisible chars
_TABLE.update({ord(c): "'" for c in "\u2018\u2019\u201b\u2032\u00b4`"})
_TABLE.update({ord(c): '"' for c in "\u201c\u201d\u201f\u2033"})
_TABLE.update({ord(c): "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2212"})


def normalize_text(text: str) -> str:
    """Matching form: NFKC, invisible chars removed, curly quotes/dashes
    straightened, lowercase, whitespace collapsed."""
    text = unicodedata.normalize("NFKC", text).translate(_TABLE)
    return " ".join(text.lower().split())


def normalize_call(raw: RawCall) -> NormalizedCall:
    utterances, ignored = [], 0
    for idx, (speaker, text) in enumerate(raw.transcript):
        original = text.strip()
        norm = normalize_text(original)
        if not norm:
            ignored += 1
            continue
        utterances.append(Utterance(index=idx, speaker=speaker.strip().lower(),
                                    text=original, normalized=norm))
    return NormalizedCall(index=raw.index, call_id=raw.call_id, agent_id=raw.agent_id,
                          timestamp=raw.timestamp, utterances=utterances,
                          metadata=raw.metadata, ignored_segments=ignored)
