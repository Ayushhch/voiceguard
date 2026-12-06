"""JSON ingestion and schema validation.

Top-level problems (unreadable file, bad JSON, no ``calls`` array) raise
``IngestionError``. Problems with an individual record never abort the batch:
the record becomes an ``ERROR`` entry and the others are evaluated normally.

Error messages name fields and positions only - never transcript content.
"""
from __future__ import annotations

import json
from datetime import datetime
from typing import Any, List, Set

from .models import (SUPPORTED_SPEAKERS, InputError, ParsedRecord, RawCall)


class IngestionError(Exception):
    """Fatal, batch-level input problem."""


def load_input(path: str) -> List[Any]:
    try:
        with open(path, "rb") as fh:
            payload = fh.read()
    except OSError as exc:
        raise IngestionError(f"cannot read input file ({type(exc).__name__})") from None
    try:
        doc = json.loads(payload.decode("utf-8-sig"))
    except UnicodeDecodeError:
        raise IngestionError("input file is not valid UTF-8") from None
    except json.JSONDecodeError as exc:
        raise IngestionError(
            f"input is not valid JSON (line {exc.lineno}, column {exc.colno})") from None
    except RecursionError:
        raise IngestionError("input JSON is nested too deeply") from None
    return validate_root(doc)


def validate_root(doc: Any) -> List[Any]:
    if not isinstance(doc, dict):
        raise IngestionError("root JSON value must be an object")
    if "calls" not in doc:
        raise IngestionError("root object is missing the required 'calls' field")
    if not isinstance(doc["calls"], list):
        raise IngestionError("'calls' must be an array")
    return doc["calls"]


def _valid_timestamp(value: Any) -> bool:
    if not isinstance(value, str) or not value.strip():
        return False
    text = value.strip()
    if text[-1] in "Zz":
        text = text[:-1] + "+00:00"
    try:
        datetime.fromisoformat(text)
    except ValueError:
        return False
    return True


def _nonempty_str(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _reject(index, code, message, record=None) -> ParsedRecord:
    cid = aid = None
    if isinstance(record, dict):
        cid = record["call_id"].strip() if _nonempty_str(record.get("call_id")) else None
        aid = record["agent_id"].strip() if _nonempty_str(record.get("agent_id")) else None
    return ParsedRecord(index=index, error=InputError(code, message),
                        call_id=cid, agent_id=aid)


def parse_calls(raw_calls: List[Any]) -> List[ParsedRecord]:
    """Validate every record. Output has exactly one entry per input record,
    in input order. Duplicate call IDs: the FIRST valid occurrence is kept; every
    later occurrence is rejected with DUPLICATE_CALL_ID (never overwritten)."""
    out: List[ParsedRecord] = []
    accepted_ids: Set[str] = set()
    for i, rec in enumerate(raw_calls):
        if not isinstance(rec, dict):
            out.append(_reject(i, "INVALID_RECORD", "record must be a JSON object"))
            continue
        missing = [k for k in ("call_id", "agent_id", "timestamp", "transcript") if k not in rec]
        if missing:
            out.append(_reject(i, "MISSING_FIELD",
                               "missing required field(s): " + ", ".join(missing), rec))
            continue
        if not _nonempty_str(rec["call_id"]):
            out.append(_reject(i, "INVALID_CALL_ID", "call_id must be a non-empty string", rec))
            continue
        if not _nonempty_str(rec["agent_id"]):
            out.append(_reject(i, "INVALID_AGENT_ID", "agent_id must be a non-empty string", rec))
            continue
        if not _valid_timestamp(rec["timestamp"]):
            out.append(_reject(i, "INVALID_TIMESTAMP",
                               "timestamp must be an ISO-8601 string", rec))
            continue
        transcript = rec["transcript"]
        if not isinstance(transcript, list):
            out.append(_reject(i, "INVALID_TRANSCRIPT", "transcript must be an array", rec))
            continue
        if not transcript:
            out.append(_reject(i, "EMPTY_TRANSCRIPT", "transcript has no segments", rec))
            continue
        metadata = rec.get("metadata", {})
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            out.append(_reject(i, "INVALID_METADATA", "metadata must be an object", rec))
            continue
        segments, bad = [], None
        for j, seg in enumerate(transcript):
            if not isinstance(seg, dict):
                bad = f"transcript[{j}] must be an object"
            elif not isinstance(seg.get("speaker"), str) or \
                    seg["speaker"].strip().lower() not in SUPPORTED_SPEAKERS:
                bad = f"transcript[{j}].speaker must be one of {list(SUPPORTED_SPEAKERS)}"
            elif not isinstance(seg.get("text"), str):
                bad = f"transcript[{j}].text must be a string"
            if bad:
                break
            segments.append((seg["speaker"], seg["text"]))
        if bad:
            out.append(_reject(i, "INVALID_SEGMENT", bad, rec))
            continue
        call_id = rec["call_id"].strip()
        if call_id in accepted_ids:
            out.append(_reject(i, "DUPLICATE_CALL_ID",
                               "call_id already used earlier in this batch", rec))
            continue
        accepted_ids.add(call_id)
        out.append(ParsedRecord(
            index=i, call_id=call_id, agent_id=rec["agent_id"].strip(),
            call=RawCall(index=i, call_id=call_id, agent_id=rec["agent_id"].strip(),
                         timestamp=rec["timestamp"].strip(), transcript=segments,
                         metadata=metadata)))
    return out
