# AUDIT_SECURITY_INVARIANTS — INV-01 … INV-20

Scope labels: **Direct** = GenLayer Direct Mode (in-process, no real consensus). **Harness** = real GenVM executor with a fake LLM provider
(not Studio, not multi-validator). **Studio** = NOT EXECUTED for every invariant. Line numbers refer to `contracts/ReviewGuard.py`
(SHA-256 `007862c0…cd59a`). Test names are in `tests/audit/` unless prefixed `direct/`.

| ID | Verdict | Code path | Evidence actually executed | Limits |
|---|---|---|---|---|
| **INV-01** Leader result visibility | **PASS** (Direct + Harness) | `validator_fn(leaders: gl.vm.Result)` line 428; SDK passes the leader result to the validator (`real_validator_fn`, SDK 545-566) | `test_control_identical_leader_and_validator_agree`, `test_stored_object_is_the_agreed_leader_result…`, Harness EXP1 (honest validator agrees) | Studio NOT EXECUTED |
| **INV-02** Safe extraction | **PASS** | `isinstance(leaders, gl.vm.Return)` line 429 before `.calldata` line 432 | `test_2_3_4_5_…` (3), `test_6_leader_vmerror_and_7_unexpected_result_types`, mutant `accepts_leader_error` killed | — |
| **INV-03** Substantive verification | **PASS** (LLM residual) | independent `_run_assessment` rerun line 433; full comparison line 436 | `test_A_*`, `test_B_*`, `test_C_*`, `test_C2_*`, `test_C3_*`; mutants `validator_always_true`, `compares_only_state`, `no_independent_rerun` killed | Equality depends on the model reproducing the same quotes; see F-01, F-04 |
| **INV-04** Complete decision binding | **PASS** | every stored field is in the canonical result or derived from it (lines 446-450); `_canonical_json` equality compares all keys | `test_D_E_F_G_…` (6 extra-field rejections), `test_H_…`, `test_stored_object_is_the_agreed…`, mutants `allow_extra_*_keys` killed | `subject` is analysed but not committed (F-02) |
| **INV-05** Finding consistency | **PASS** | line 436 | A, A′, B, C, C2, C3, I | — |
| **INV-06** Missing-item consistency | **NOT APPLICABLE** | no missing-item or detected-field result exists; the nearest analogue (set of reason codes) is covered by INV-05 / test B | — | — |
| **INV-07** Recommendation integrity | **NOT APPLICABLE** | no recommendation field; the classification is derived (line 198) | extra field `recommendation` rejected (`test_D_E_F_G…`) | — |
| **INV-08** Threshold safety | **NOT APPLICABLE** (no score) | The only actionable boundary is `findings ≥ 1` in `_derive_classification` | 0↔1 boundary tested both ways (A, A′) | — |
| **INV-09** Source binding | **PARTIALLY VERIFIED** | `source_sha256` stored (387; `SOURCE_MISMATCH` 419), recomputed (`SOURCE_MISMATCH`), required in the result, re-checked in `get_review` | `test_J_wrong_source_commitment`; `direct/test_source_guards`; mutants `skip_digest_check`, `skip_source_mismatch` killed | **Subject is not committed (F-02)**; text only is bound |
| **INV-10** Policy binding | **PASS** | `POLICY_VERSION` in record, prompt, result; `POLICY_UNSUPPORTED` check | `test_K_wrong_policy_version`, mutant `skip_policy_check_in_result` killed | Single policy version, no upgrade path |
| **INV-11** Record identity | **PASS** | `_record_key` 186; fixed-length owner hex + `:` + nonce without `:` | `test_three_overlapping_submissions…`, `test_two_wallets_evaluating_interleaved…`, `test_owner_spoofing…`; second reviewer read-verified injectivity | — |
| **INV-12** No wallet-list diff | **PASS** | exact `(owner, nonce)` in both write methods and the view; no list or "latest" method | `test_no_global_latest_state_and_no_list_diff_api` | — |
| **INV-13** Consensus-before-storage | **PARTIALLY VERIFIED** | all writes after `run_nondet_default` (446-450) | Direct mutant `write_before_consensus` killed; Harness EXP2 (failed tx leaves record untouched) | Rollback on disagreement is network behaviour, NOT VERIFIED; Direct shows partial fields on a post-consensus failure (F-03); EXP2 only shows harness discards failed-tx writes |
| **INV-14** Failure is not success | **PARTIALLY VERIFIED** | `_llm_fail`, `return False`, `EVALUATION_UNUSABLE` | `test_1_…`, `test_2_3_4_5_…`, `test_6_…`, `test_8_9_10_…` (6), `test_9_x_…`, `test_validator_exception_…`, Harness EXP1 | Undetermined/UNDETERMINED consensus and validator crash on the network NOT VERIFIED |
| **INV-15** Retry safety | **PARTIALLY VERIFIED** | state stays SUBMITTED unless the final line runs | `test_three_overlapping…` (one failure then retry), `test_11_…`, Harness EXP2 | Direct leaves partial non-state fields after a post-consensus failure (F-03); no network test |
| **INV-16** Input limits | **PASS** (Direct, indicative timing) | length first (163), then bytes, then one bounded scan; bounded loops | `test_hostile_submission…` (11), `test_length_check_precedes_the_character_scan_deterministically`, `test_model_output_limits…`, `test_no_regex_no_while_and_no_recursion…`, max time 3.3 ms | No gas measurement (Direct is not metered); N-4 is a liveness limit |
| **INV-17** Injection resistance | **PARTIALLY VERIFIED** | constant `POLICY_TEXT`; subject and review as JSON literals (262) | 16 required adversarial inputs, confusable-quote, signature test; `direct/test_adversarial` | Real model behaviour NOT VERIFIED (F-01); invisible filter incomplete (N-1); marker `digest[:16]` is not a boundary |
| **INV-18** Evidence integrity | **PASS** | `_canonicalize` 206-260: quote 8-200, `text[s:e]==quote`, first occurrence, code-point offsets | `test_leader_proposals_the_validator_must_refuse…` (16 forged proposals, 0 LLM calls each), `test_confusable_quote…`, `direct/test_schema`, second reviewer's 150-case Unicode round-trip fuzz | Quote need not *support* its reason code (F-07 note) |
| **INV-19** No false corroboration | **NOT APPLICABLE** | no external source is used | — | — |
| **INV-20** Deployment consistency | **NOT VERIFIABLE** | nothing deployed | see AUDIT_SOURCE_DEPLOYMENT_MATCH.md | — |

Totals: **PASS 10** (01, 02, 03, 04, 05, 10, 11, 12, 16, 18) · **PARTIALLY VERIFIED 5** (09, 13, 14, 15, 17) ·
**NOT APPLICABLE 4** (06, 07, 08, 19) · **NOT VERIFIABLE 1** (20) · **FAIL 0**. (10+5+4+1 = 20.)

No PASS in this table means "secure"; it means the code path was read and at least one executed test exercises it in the stated mode.
