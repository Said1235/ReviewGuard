# AUDIT_REMEDIATION_PLAN

Nothing below has been applied. The audit was read-only on `contracts/ReviewGuard.py`; any contract change needs explicit authorization, a failing
test first, a full re-run (Direct, real-engine script, mutation runner) and a new SHA-256 in the reports.

## Priority 0 — before any deployment (no contract change)
| # | Action | Closes |
|---|---|---|
| R0-1 | Run the Studio template (`tests/integration/test_reviewguard_studio.py`) on a **test** network with ≥ 3 validators and a real LLM; success requires status ACCEPTED/FINALIZED **and** execution result FINISHED_WITH_RETURN | INV-01/13/14/15 network gaps, F-04 |
| R0-2 | Correct documentation: `THREAT_MODEL.md` T5 and `SECURITY_INVARIANTS.md` I-16 ("a listed set of invisible characters", not all); R-03 (the contract has no hash-to-record lookup, so "key on `source_sha256`" is not possible) | N-1 wording, F-07 |
| R0-3 | State in the user-facing description that `subject` is submitter-supplied context and verdicts are per `(owner, nonce)` | F-02, F-07 |
| R0-4 | Deployment checklist in AUDIT_SOURCE_DEPLOYMENT_MATCH.md with the SHA-256 | INV-20 |

## Priority 1 — small, low-risk contract changes (need authorization)
| # | Change | Test to add first |
|---|---|---|
| R1-1 | Compute `classification`, `findings` text and `result_hash` into locals, then assign, and set `state` last (lines 446-450) | failure after hash computation leaves **no** field changed; assert `classification == ""` and `findings == ""` |
| R1-2 | Extend `_INVISIBLE` (U+00AD, U+034F, U+3164, U+FFA0, U+2800, U+180B–180D, U+FFF9–FFFC, U+2065, U+1D173–1D17A, U+E0100–E01EF); decide a policy for U+FE00–FE0F (emoji) | flip the 11 `test_N1_…` cases to expect rejection; keep emoji tests |
| R1-3 | Raise `MAX_LLM_REPLY_CHARS` (e.g. 8000) or check the cap after parsing | reply of four 200-char CJK quotes escaped as `\uXXXX` must be accepted |
| R1-4 | Remove the dead check at lines 245-246 or cover it with a test | — (optional) |

## Priority 2 — design options (decision by the project owner)
| # | Option | Trade-off |
|---|---|---|
| R2-1 | Commit to the subject: `source_sha256 = sha256(subject ‖ text)` or a second digest; include it in the result | changes the record format and every digest test |
| R2-2 | Index `source_sha256 → keys` so consumers can see every verdict for a text | more storage, new view method, new audit |
| R2-3 | Per-owner record cap or fee | policy decision |
| R2-4 | Allow agreement on a matching deterministic business error | liveness vs fail-closed; only after Studio evidence |

## Priority 3 — process
* Pin `requirements.txt` versions and re-run `pip-audit` on each release.
* Enable strict mocks in the dev suite and mark the four intentional negative tests (F-08).
* Keep `tests/audit` in CI; note that several integrity properties are killed only by `tests/direct` (F-10), so both suites must run.
* Obtain a **human** independent review: this audit was performed by the same assistant that wrote the contract (a read-only subagent helped, but it is not an independent party).
