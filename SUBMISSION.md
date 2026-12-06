# VoiceGuard — Submission (Problem 4: AI Voice Agent Safety & Invariant Verification)

**Candidate:** Ayushman Singh · **College / Roll no.:** VIT Bhopal University / 23BCE11124 · **Repo / commit SHA:** [URL] / [SHA]

## 1. Problem Definition
Autonomous voice agents handling ~100,000 calls/day cannot be audited by hand. The task is a validation framework that
continuously checks calls for policy violations and verifies guarantees about the audit itself. This submission is a
**single-process prototype** that audits text transcripts against four *demonstration* policies (not Yubi's official ones)
and machine-checks its own output. It is not deployed, not real-time, and not proven at 100k calls/day.

## 2. Solution Approach with usecase
An evaluator supplies a JSON batch of calls. Each record is validated, normalized, evaluated by the rule engine, assigned
`PASS`/`FLAGGED`/`ERROR`, and the finished report is audited by an invariant checker before a JSON report and terminal
summary are produced. Example: an agent saying "I guarantee you will earn 20% returns" yields a HIGH `FINANCIAL_GUARANTEE`
finding with the exact clause as evidence; "I can't guarantee any returns" passes. Trade-off: transparent rules over opaque models, so findings are explainable and testable.

## 3. User Interface Design
CLI + JSON only (no GUI): `python run.py`, or `python -m voiceguard.cli --input … --output …`. The terminal summary shows counts, status and rule IDs, never transcript text. 

## 4. System Architecture & Technical Approach
Standard library only. Modules: `ingestion` (schema validation, duplicate handling) → `normalizer` (NFKC, invisible
characters, curly quotes, case, whitespace; original text kept as evidence) → `policy_engine` + `rules` (regex rules with
per-rule guard patterns, evaluated per clause of **agent** utterances only; configurable via `config/policies.json`:
enable/disable, severity, extra patterns) → `evaluator` (status, `max_severity`, deterministic `run_id`) → `invariants` →
`reporter`/`cli`. Adding a rule needs one class and a registry entry. The commitment rule treats
`system` utterances and `metadata.confirmed_actions` as evidence, so it only flags claims unsupported by the input.

## 5. Invariants, Concurrency & Edge Conditions
The checker audits the **output report**: (1) accepted `call_id`s are non-empty and unique; (2) one valid terminal status
per call; (3) findings reference their own call and a known rule; (4) valid severity, non-empty evidence; (5) PASS ⇔ no
findings, FLAGGED ⇔ ≥1; (6) ERROR carries an error object and is never a clean PASS; (7) total input = evaluated + rejected,
with all counters recomputed; (8) re-running identical input/policy yields an equivalent report (only `generated_at` varies).
Duplicate IDs: first kept, later ones `ERROR`. Empty or all-blank transcripts are `ERROR`. Internal exceptions become
`ERROR`, never `PASS`. Tests (69, `unittest`) cover: empty batch, empty/very long transcripts, Unicode/zero-width/case
variants, extra fields, malformed timestamps, malformed record among valid ones, customer-only risky speech, rejected
quotes, multi-violation calls, repeated phrases, regex-pathology timing, and mutation tests proving each invariant fires.
**Concurrency is not implemented**; the prototype is single-process.

## 6. Empirical Benchmarks & Performance Metrics
Measured with `python -m voiceguard.benchmark --calls 5000`: Python 3.12.3 CPython, Linux x86_64, 1 CPU; 5,000 deterministic
synthetic calls (55,240 segments), one process, including invariant checking: **1.95 s ≈ 2,570 calls/s**, ≈28,400
segments/s, peak RSS ≈52 MB (process-wide). The 15-call sample run finishes in well under a second. Synthetic text is short and unlike real
transcripts; no latency percentiles or multi-core numbers were measured. This is a local prototype benchmark, not a capacity
claim; re-run on your machine and update the figures.

## 7. Trade-Off Analysis & Scalability Limits
Rules are transparent, deterministic, cheap and auditable, but are phrase matching, not understanding: paraphrases are
missed, some benign phrasing may be flagged, and multi-turn context is not modelled. 100,000 calls/day averages ≈1.2
calls/s, but peaks, transcript length and any future model inference matter more than the average. **Proposed (not
implemented)** scale-out: voice platform publishes completed-call events to a durable queue → stateless evaluator workers
(horizontal scaling, versioned policy config) → idempotent writes keyed by `call_id` + policy version → separate analytics
store; bounded retries with a dead-letter queue; monitoring of queue lag, latency, error rate and per-rule finding rates.
10× bottlenecks: transcript size, storage throughput, retries, any semantic model.

## 8. AI Assistance Audit Log (Mandatory)
**Tools used:** Claude (Anthropic) in the claude.ai chat interface generated the initial code, tests and docs from the
provided specification; I reviewed, ran and edited the result. [Add any other tools you used.]

**Flawed generated logic found:** the generated `build_policy` began with `config = config or {}`. The test
`test_policy_config` (which feeds invalid configs) failed because an empty-list config `[]` is falsy and was silently
replaced by the default policy, so a malformed policy file would run as if valid. **Diagnosis:** the failing assertion
expected `PolicyConfigError`; tracing showed `or` conflated "missing" with "invalid but falsy". **Fix:** only `None`
defaults to `{}`; any non-object raises. The test was kept unchanged and now passes.
[Add any further issues you personally observed.]
