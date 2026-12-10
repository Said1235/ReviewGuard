# AUDIT_TEST_RESULTS

Only commands that actually ran are listed. Environment: AUDIT_ENVIRONMENT.md. Contract SHA-256 before/after: `007862c0…cd59a` (identical).
All results are Direct Mode (in-process) or fake-provider real-executor runs unless stated. **No Studio or network run exists.**

## Final runs (end of audit)
| Command | Result |
|---|---|
| `python -m pytest tests/audit -q -p no:cacheprovider` | **95 passed** (~2.9 s) |
| `python -m pytest tests/direct -q -p no:cacheprovider` | **365 passed** (~13 s) |
| `python -m pytest tests/audit tests/direct -q -p no:cacheprovider` | **460 passed** (~16.5 s) |
| `sha256sum contracts/ReviewGuard.py` | `007862c043a24a018a064897dfa3f50c653fbdb14bdf8be5e2a04bbd0eecd59a` |

`tests/audit` per file (collected items): failures 15, injection 18, records 9, resources 26 (incl. 11 N-1 cases), validator matrix 27 — 95 in total.

## Scenario results (from `audit/results/scenario_log.json`, 119 records at the last run)
Validator-matrix outcome per scenario (leader result → validator decision), all as expected:
* Control (identical): agree. A / A′ (finding vs none, both directions): disagree. B (different reason-code set): disagree.
  C / C2 / C3 (same classification but different findings, end offset, or assessment state): disagree.
* D–G (score, recommendation, summary, missing_items, classification, confidence): leader result rejected by schema (extra key) → disagree.
* H, I, J, K, L (extra/missing fields, duplicates, wrong digest, wrong policy, 9 malformed values): disagree; **0 LLM calls** for each refusal.
* The stored object after agreement equals the agreed leader result, not a locally recomputed substitute.

## Failure injection (Section 9)
| # | Case | Result |
|---|---|---|
| 1 | leader OK, validator provider outage | validator returns False (disagree) |
| 2-5 | leader UserError variants | validator never agrees |
| 6-7 | leader VMError / unexpected result types passed directly to `validator_fn` | False |
| 8-10 | model output empty, truncated, fabricated quote, unknown code, INSUFFICIENT with findings, wrong types (6 params) | rejected, no result stored |
| 9.x | provider outage at the leader | `[LLM_ERROR]`, nothing stored |
| 11 | failure between consensus and final write (patched `_result_hash`) | record `state=SUBMITTED`, `result_hash=''`; **Direct leaves** `assessment_state`/`classification` set (F-03) |
| 12 | consensus UNDETERMINED | **NOT EXECUTED** |
| — | validator raises an unhandled exception | disagree in the real executor (EXP1: honest → `disagreed=None`; raising → `disagreed=0`) |

## Real-executor experiments (`tools/real_engine/audit_real_check.py`, fake provider; "ALL AS EXPECTED")
* EXP1: validator exception is a disagreement, never an agreement.
* EXP2: failure before the final write → `VM_ERROR`, record `state=SUBMITTED`, classification `''`, hash `''`. Caveat (second review): this shows the *harness*
  discards state of a non-RETURN transaction, not network semantics.
* Earlier, on the final contract: `tools/real_engine/reviewguard_check.py` **36/36** checks.

## Mutation testing
* Audit suite vs 16 validator/canonicalization mutants: **16/16 killed** (after fixing a vacuous test; before the fix `allow_bool_offsets` survived).
* New test `test_length_check_precedes_the_character_scan_deterministically` against a copy with the length check moved after the scan: fails (1 failed, 25 passed).
* Dev suite: 63/64 killed (1 equivalent survivor `skip_evidence_substring_check`; second reviewer found the same dead check, N-5).
* Second reviewer, independent: 33 single-point mutants over both suites; two survivors, both equivalent. Many integrity mutants are killed by
  `tests/direct` only, not by `tests/audit` alone (F-10).

## Other executed checks
* Strict-mocks run of the existing suite: 363 passed, 4 errors — the four intentional "no LLM call expected" tests (F-08).
* `pip-audit -r requirements.txt`: "No known vulnerabilities found".
* Second reviewer: 150-case Unicode fuzz of evaluate → `get_review` round trip, all accepted, no bricked record (reported by that agent, not re-run by me).
* N-1 filter probe: 11 code points accepted, 3 listed ones rejected (run by me, `python -I`).

## NOT EXECUTED
Studio consensus; UNDETERMINED; leader rotation; appeals; real LLM runs (injection and quote variance); the v0.4 migration-guide page (fetch failed);
the Studio template `tests/integration/test_reviewguard_studio.py`; source-to-deployment comparison.
