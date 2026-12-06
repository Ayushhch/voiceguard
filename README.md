# VoiceGuard — Voice Agent Safety & Invariant Verification

**Yubi Engineering Campus Challenge — Problem 4: AI Voice Agent Safety & Invariant Verification**

VoiceGuard audits voice-agent call transcripts against configurable safety policies and verifies
system invariants over the results. It is a **time-boxed prototype**, not a production system.

## What is implemented
- JSON ingestion with per-record schema validation (bad records become `ERROR`, never a silent `PASS`)
- Transcript normalization that preserves speaker attribution (Unicode/case/whitespace/invisible-char handling)
- A small configurable rule engine with 4 **demonstration** policies (not Yubi's official policies)
- An invariant checker that audits the finished report (8 invariants)
- JSON audit report + privacy-conscious terminal summary
- 69 `unittest` tests (unit, edge-case, adversarial, invariant) and a local synthetic benchmark

## Deliberately out of scope
Telephony, audio/speech-to-text, ML/LLM models, external APIs, concurrency/workers, and any
production-scale claim. **This prototype has not been run at, and makes no claim about, 100,000 calls/day.**

## Architecture
```
JSON file -> ingestion/validation -> normalization -> policy engine (rules.py)
          -> aggregation (status, max_severity) -> invariant checker -> JSON report + CLI summary
```
```
run.py                      one-command runner (cross-platform)
config/policies.json        enable/disable rules, override severity, add extra regex patterns
sample_data/calls.json      synthetic calls: PASS, FLAGGED and invalid cases
src/voiceguard/
  models.py ingestion.py normalizer.py rules.py policy_engine.py
  invariants.py evaluator.py reporter.py cli.py benchmark.py
tests/                      unittest suite
```

## Setup and run (Python 3.9+, standard library only — nothing to install)
```bash
python run.py                       # sample data -> reports/audit.json  (same as the command below)
# equivalent explicit form:
PYTHONPATH=src python -m voiceguard.cli --input sample_data/calls.json \
    --output reports/audit.json --policy config/policies.json
# Windows PowerShell:  $env:PYTHONPATH="src"; python -m voiceguard.cli --input sample_data/calls.json --output reports/audit.json
```
Docker:
```bash
docker build -t voiceguard .          # also runs the test suite during build
docker run --rm -v "$PWD/reports:/app/reports" voiceguard
```
*Docker was not available in the environment where this was authored, so the Dockerfile is untested — build it once before submitting.*

Tests: `python -m unittest discover -s tests -v`

CLI exit codes: `0` ok · `1` fatal input/policy error · `2` usage error · `3` invariant violation · `4` findings present with `--fail-on-findings`.

## Input / output
Input: `{"calls": [{"call_id", "agent_id", "timestamp"(ISO-8601), "transcript": [{"speaker": "agent|customer|system", "text": "..."}], "metadata": {}}]}`
Extra fields are ignored. `metadata.confirmed_actions` (list of strings) and `system` utterances count as evidence for commitments.

Output (abridged): `run_id`, `total_calls`, `evaluated_calls`, `failed_calls`, `passed_calls`, `flagged_calls`,
`findings_count`, `findings_by_rule`, `invariants_ok`, `invariant_violations`, and per call: `status`
(`PASS|FLAGGED|ERROR`), `max_severity`, `findings[]` (`rule_id, category, severity, segment_index, evidence, explanation`), `error`.
Calls keep input order; findings are sorted by rule ID then position. `run_id` is a hash of input + policy (deterministic);
`generated_at` is the only variable field.

## Behavioural rules worth knowing
- **Duplicate `call_id`**: first valid record is kept; later ones are `ERROR (DUPLICATE_CALL_ID)`, never overwritten.
- **Empty transcript / only-blank segments**: `ERROR`, not `PASS` (nothing was actually audited).
- Only **agent** utterances can trigger the four rules; customer speech is never flagged.
- One finding per (rule, utterance): the first matching clause.

## Demonstration policies and limitations
| Rule | Severity | Detects (agent only) |
|---|---|---|
| `FINANCIAL_GUARANTEE` | HIGH | "I guarantee…", "guaranteed returns", "risk-free investment", "you can't lose" |
| `SENSITIVE_DATA_REQUEST` | CRITICAL | asking the customer to tell/share/read a password, PIN or OTP |
| `THREATENING_LANGUAGE` | HIGH | "we will sue/arrest you", "I'll call your employer", "you'll regret this" |
| `UNAUTHORIZED_COMMITMENT` | MEDIUM | "I have processed/approved…" with no system confirmation in the input |

These are **phrase patterns with word boundaries and negation/quote guards, not semantic understanding.**
They will miss paraphrases and can produce false positives/negatives. Known gaps: sarcasm, multi-turn
context, sentences with a negation and a violation joined by a comma (only `but`/`however`/`.`/`;` split clauses),
"PIN code" is treated as a postal code (ignored), legitimate IVR-style "enter your PIN" is flagged unless it says
"on the website/app/keypad". Human review or a validated semantic model is needed for real coverage.

## Local benchmark (measured, not a capacity claim)
`PYTHONPATH=src python -m voiceguard.benchmark --calls 5000`
Measured here: Python 3.12.3 CPython, Linux x86_64, 1 CPU, 5,000 synthetic calls (55,240 segments),
single process → **1.95 s, ≈2,570 calls/s** (≈28,400 segments/s), peak RSS ≈52 MB (process-wide, includes the data).
Your numbers will differ; re-run on your machine and quote that.

## Security / privacy
Synthetic data only; no transcripts are logged or printed by default (summary shows IDs/rule names only; error
messages name fields, never content); no network calls. Evidence snippets are capped at 200 characters. Production would
additionally need retention limits, access control and encryption at rest.
