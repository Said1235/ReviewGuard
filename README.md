# ReviewGuard

One GenLayer **Intelligent Contract** (`contracts/ReviewGuard.py`, GenVM v0.4) that makes an **evidence-based textual assessment of a submitted review**
under a fixed, contract-defined policy. It is not a DApp: no frontend, no backend, no second contract.

> **Status: NOT DEPLOYED.** The audit verdict is **CONDITIONALLY READY — SPECIFIED LIMITATIONS REMAIN**. Studio (real consensus) has **not** been tested
> and source-to-deployment matching has **not** been proven. See [`audit/AUDIT_EXECUTIVE_SUMMARY.md`](audit/AUDIT_EXECUTIVE_SUMMARY.md) before any deployment.

## What it does (and does not)
It reports whether a review text shows any of four **textual indicators**, each backed by an exact quote from the text:

| Reason code | Meaning |
|---|---|
| `INTERNAL_CONTRADICTION` | the text contradicts itself |
| `PROMOTIONAL_CONTENT` | the text reads as advertising |
| `SPAM_LIKE_CONTENT` | spam-like patterns |
| `OFF_TOPIC_CONTENT` | the text does not concern the stated subject |

Classifications (derived by the contract, never accepted from a model): `NO_CLEAR_SIGNAL`, `SUSPICIOUS_INDICATORS`, `INSUFFICIENT_CONTEXT`.

It **never** says a review is fake or authentic, that a purchase happened, who wrote it, or that accounts are related. Every response carries a `notice`.
Treat the result as an indicator, not proof. Stored texts are **public**: do not submit private data.

## Interface
| Method | Kind | Purpose |
|---|---|---|
| `submit_review(subject, nonce, text) -> str` | write | validates, hashes and stores one review; returns the record key (no LLM) |
| `evaluate_review(owner, nonce)` | write | owner only; runs the assessment under validator consensus, then stores the result |
| `get_review(owner, nonce) -> dict` | view | returns the record, re-verifying evaluated ones |
| `get_policy() -> dict` | view | policy version, reason codes, limits, notice |

A record is identified by `owner_checksum_hex:nonce` (nonce: 1–64 chars of `A-Za-z0-9_-`). Limits: review ≤ 2000 characters and ≤ 4000 UTF-8 bytes,
subject 3–120 characters. Details: [`SPEC.md`](SPEC.md).

## How consensus works (short)
The model returns only `{assessment_state, findings:[{reason_code, quote}]}`. The contract derives offsets and the classification, canonicalizes the
complete result, and the validator re-runs the same frozen prompt independently and compares the **complete canonical result exactly** (no score, no
tolerance). Leader failure raises `[LLM_ERROR]`; the validator returns `False` when it cannot verify; nothing is stored before consensus. Uses
`gl.vm.run_nondet_default` (sandboxed validator).

## Repository layout
| Path | Content |
|---|---|
| `contracts/ReviewGuard.py` | the contract (only production code) |
| `SPEC.md`, `ARCHITECTURE.md` | behaviour and design |
| `SECURITY_INVARIANTS.md`, `THREAT_MODEL.md` | invariants I-01…I-20, threats and residual risks |
| `TEST_PLAN.md`, `VERIFICATION_REPORT.md`, `OFFICIAL_SOURCES.md` | tests, exact results and limits, sources |
| `audit/` | independent audit: `AUDIT_EXECUTIVE_SUMMARY.md`, `AUDIT_FINDINGS.md`, `AUDIT_TEST_PLAN.md`, `AUDIT_TEST_RESULTS.md`, `AUDIT_SECURITY_INVARIANTS.md`, `AUDIT_ENVIRONMENT.md`, `AUDIT_SOURCE_DEPLOYMENT_MATCH.md`, `AUDIT_REMEDIATION_PLAN.md`, `AUDIT_TRACEABILITY_MATRIX.md` |
| `tests/direct/` | Direct Mode suite (365 tests) |
| `tests/audit/` | audit suite (95 tests; strict mocks forced on) |
| `tests/integration/test_reviewguard_studio.py` | Studio template — **not executed** |
| `tools/` | mutation runner and mutants; `tools/real_engine/` real GenVM executor harness with a fake LLM provider |
| `CLAUDE.md` | working rules for AI assistants on this repo |

## Running the tests
Requires Python 3.12+ and the packages in `requirements.txt` (the linter is a pre-release: `pip install --pre "genvm-linter==0.11.1rc2"`).
```bash
python -m venv venv && . venv/bin/activate && pip install -r requirements.txt
export GENVM_VERSION=v0.6.0-rc14                       # avoids a GitHub API 403 in the linter
python -m pytest tests/direct -q -p no:cacheprovider   # 365 passed at the last run
python -m pytest tests/audit  -q -p no:cacheprovider   # 95 passed at the last run
genvm-lint check contracts/ReviewGuard.py              # E010 and E014 are known false positives here
python tools/mutation_runner.py contracts/ReviewGuard.py tools/mutants_reviewguard.py
```
Real-engine script (real GenVM executor, **fake** LLM provider, not Studio): see `tools/real_engine/README.md` and `CLAUDE.md`.
Direct Mode does not simulate real consensus, UNDETERMINED, rotation or real LLM variance.

## Known limitations (from the audit)
* A steerable or non-deterministic LLM can still decide the verdict, and exact equality can reduce liveness (F-01, F-04).
* Verdicts belong to `(owner, nonce)`, not to the text: the same text can be submitted repeatedly and cannot be looked up by hash (F-07).
* The invisible-character filter is a blocklist and is incomplete (N-1); the subject is not covered by the source hash (F-02).
* Open items and the remediation plan: [`audit/AUDIT_REMEDIATION_PLAN.md`](audit/AUDIT_REMEDIATION_PLAN.md).

## Deployment
Nothing has been deployed by this project. Before any deployment run the Studio template on a **test** network and follow
[`audit/AUDIT_SOURCE_DEPLOYMENT_MATCH.md`](audit/AUDIT_SOURCE_DEPLOYMENT_MATCH.md). Never put private keys, seed phrases or API keys in this repository
(`.env.example` contains none).

Reviewed contract SHA-256: `007862c043a24a018a064897dfa3f50c653fbdb14bdf8be5e2a04bbd0eecd59a`.
No guarantee of security is given: tests and an audit reduce risk, they do not prove its absence.
