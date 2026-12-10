# ReviewGuard — Independent security, consensus, logic and implementation audit: executive summary

Audited artifact: `contracts/ReviewGuard.py` (GenVM v0.4, 516 lines) — SHA-256 `007862c043a24a018a064897dfa3f50c653fbdb14bdf8be5e2a04bbd0eecd59a`.
Mode: read-only on production code (hash identical at start, after experiments, and at the end).
Honest framing: the auditor is the same assistant that wrote the contract. A separate read-only agent performed a second pass, and its claims were
partly re-verified, but this is **not** a third-party human audit. A passing test suite does not prove the absence of vulnerabilities.

## FINAL VERDICT

**CONDITIONALLY READY — SPECIFIED LIMITATIONS REMAIN**

This means: no CRITICAL or HIGH defect was found in the code that was tested, but the contract is **not cleared for deployment or resubmission** until the
conditions below are met. It is not "audit passed".

### Conditions / limitations (all stated, none hidden)
1. **Real Studio consensus was NOT tested.** All evidence is Direct Mode and a real-executor harness with a fake LLM provider. Rollback on
   disagreement, UNDETERMINED, rotation, appeals and validator-crash behaviour on the network are NOT VERIFIED.
2. **Source-to-deployment matching was NOT proven**: nothing is deployed; INV-20 is NOT VERIFIABLE (checklist provided).
3. **Residual LLM risk (F-01, MEDIUM):** leader and validators receive the same prompt. A model that obeys injected text, or a model whose
   quotes vary between runs, still decides the outcome. Exact equality fails closed (liveness cost, F-04) but cannot make the model honest.
   No real-model injection test was run.
4. **F-07 (MEDIUM):** a verdict is bound to `(owner, nonce)`, not to the text; the same or someone else's text can be submitted repeatedly and
   cannot be looked up by hash. Documentation (R-03) must be corrected.
5. **N-1 (LOW):** the invisible-character filter is a blocklist and misses variation selectors (incl. U+E0100…), U+00AD, U+034F, U+3164, U+2800 and others;
   the T5/I-16 wording overstates it.
6. Open LOW/INFO items: F-02 (subject not committed), F-04, N-4 (reply cap vs escaped non-ASCII), F-03 (write ordering), F-05..F-09.

## Counts
| Severity | Count | IDs |
|---|---|---|
| CRITICAL | 0 | — |
| HIGH | 0 | — |
| MEDIUM | 2 | F-01, F-07 |
| LOW | 5 | N-1, F-02, F-04, N-4, F-10 (F-10 fixed in the suite) |
| INFO | 6 | F-03, F-05, F-06, F-08, F-09, N-5 |

Invariants: PASS 10 · PARTIALLY VERIFIED 5 · NOT APPLICABLE 4 · NOT VERIFIABLE 1 · FAIL 0 (AUDIT_SECURITY_INVARIANTS.md).
Tests executed at the end: `tests/audit` 95 passed; `tests/direct` 365 passed; combined 460 passed (AUDIT_TEST_RESULTS.md).

## Section 1 — Inventory and call graph
* Imports: standard library + `genlayer` only. Storage: one `TreeMap[str, Review]`. No admin/config/setter surface, no `re`, no `while`, no recursion (AST test).
* Public methods: `submit_review` (write), `evaluate_review` (write, non-deterministic), `get_review` (view), `get_policy` (view).
```
submit_review → _validate_submission → _check_nonce, _has_forbidden_chars → _record_key → storage write (SUBMITTED)
evaluate_review → _owner_hex, _check_nonce, sender check, state/policy/digest checks → _build_prompt
   → gl.vm.run_nondet_default(leader_fn, validator_fn)
        leader_fn:    _run_assessment → exec_prompt → _parse_llm_reply → _proposal_from_llm → _canonicalize
        validator_fn: isinstance Return → _canonicalize(leader) → _run_assessment (independent) → canonical-JSON equality
   → _canonicalize(result) → derive classification → write fields → result_hash → state=EVALUATED
get_review → re-verifies EVALUATED records (digest, evidence, order, classification, result hash)
```

## Section 5 — Threshold map
No numeric score, recommendation, summary or missing-items field exists. The only actionable boundary is `findings ≥ 1` (SUSPICIOUS_INDICATORS) vs 0
(NO_CLEAR_SIGNAL), plus `assessment_state = INSUFFICIENT` (INSUFFICIENT_CONTEXT, with zero findings). Both sides of the boundary were tested (A, A′).
INV-06/07/08 are NOT APPLICABLE.

## Section 8 — State machine
`(none) —submit→ SUBMITTED —evaluate (consensus + final write)→ EVALUATED` (terminal; re-evaluation → `ALREADY_EVALUATED`).
A failed, disagreed or undetermined evaluation leaves `SUBMITTED`. Direct Mode showed that a failure *after* consensus can leave non-state fields written (F-03); the harness showed none.

## Section 12 — External data
NOT APPLICABLE: no web access in the contract, no external sources, no corroboration logic.

## Section 21 — The 25 questions
1. Validator receives the leader's `gl.vm.Result`? **YES** — `validator_fn(leaders: gl.vm.Result)` line 428; SDK 545-566; tests control, 2-7.
2. Verifies type before `.calldata`? **YES** — line 429 before 432.
3. Extracts the complete leader proposal? **YES** — `_canonicalize(leaders.calldata, …)` line 432, strict schema.
4. Independently analyses the same source? **YES** — `_run_assessment` with the same frozen prompt (line 433); LLM-dependent (F-01).
5. Verifies every actionable finding? **YES** — full canonical equality, tests A, B, C, C2, C3.
6. Verifies every missing-item / detected-field result? **YES, vacuously for missing items** (no such field; extras rejected); the detected reason-code set is verified (test B).
7. Verifies authoritative recommendations? **YES, vacuously** — no recommendation field exists; classification is derived by the contract.
8. Protects every score and threshold? **YES, vacuously** — no score exists; the `findings ≥ 1` boundary is covered by an exact comparison.
9. Can contradictory findings still be accepted? **NO** (tests A, A′, B, C, C2, C3; Direct). Network behaviour NOT VERIFIED.
10. Can materially different reports be stored under the same overall status? **NO** — the whole result is compared and the stored object equals the agreed result.
11. Is the exact source cryptographically committed? **YES for the review text** (`source_sha256`); **NO for the subject** (F-02).
12. Does the validator check the same commitment? **YES** — digest is part of the canonical result and is checked (test J).
13. Can two concurrent submissions from one wallet be confused? **NO** (records tests; key includes the nonce).
14. Does any code use wallet-list differences? **NO** (read + test).
15. Is every record retrieved by an exact identifier? **YES** — `(owner, nonce)` → key.
16. Can a global latest-result variable overwrite another user's result? **NO** — no such variable exists.
17. Can malformed LLM output become a successful result? **NO** (Section 9 cases 8-10; 16 forged proposals; fuzz).
18. Can a validator exception be mistaken for agreement? **NO** in the real executor harness (EXP1); network behaviour NOT VERIFIED.
19. Can an undetermined transaction leave a false successful state? **NOT VERIFIED** — UNDETERMINED needs Studio; code writes `EVALUATED` only after consensus, and the harness showed an untouched record after a failure.
20. Are processing and resources bounded? **YES** — Direct evidence, no gas measurement (INV-16).
21. Prompt-injection tests executed? **YES** — 16 inputs, structure plus an obeying mock; real model NOT executed.
22. Contradictory leader/validator tests executed? **YES** — Direct matrix; the real engine could not forge leader data.
23. Real Studio consensus tests executed? **NO.**
24. Exact reviewed source matched to a deployment? **NO / NOT VERIFIABLE** — nothing is deployed.
25. Safe to resubmit? **NOT VERIFIED — not yet.** Resubmit after R0-1 (Studio run) and R0-2 (doc corrections); consider R1-1..R1-3.

## What was audited, and how
Discovery; docs and SDK check; validator data-flow; adversarial matrix A-L; failure injection (11 Direct cases, 2 real-executor experiments); injection;
resource bounds; storage; permissions; mutation of the audit suite; dependency scan; second review. Details: AUDIT_FINDINGS.md, AUDIT_TEST_PLAN.md,
AUDIT_TEST_RESULTS.md, AUDIT_REMEDIATION_PLAN.md, AUDIT_TRACEABILITY_MATRIX.md, AUDIT_ENVIRONMENT.md, AUDIT_SOURCE_DEPLOYMENT_MATCH.md.

Nothing was deployed, no transaction was sent, no key was requested, and the contract was not modified.
