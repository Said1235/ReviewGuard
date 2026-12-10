# AUDIT_TEST_PLAN

Legend: **EXECUTED** (ran in this session; results in AUDIT_TEST_RESULTS.md) · **PROPOSED** (not run) · **N/A** (property does not exist in ReviewGuard).
Executed tests live in `tests/audit/` and reuse the Direct-Mode fixtures; the real-engine experiments are in `tools/real_engine/audit_real_check.py`.
Strict mocks are forced on for the audit suite (an unused mock is an error).

| Audit section | Test / experiment | Status |
|---|---|---|
| 3-4 Validator data flow, A (leader finding / validator none), A′ (reverse) | `test_A_leader_reports_finding_validator_reports_none`, `test_A_reverse_…` | EXECUTED |
| 4-B Detected-field set difference | `test_B_detected_field_set_difference` | EXECUTED |
| 4-C Same classification, different findings / end offset / assessment state | `test_C_…`, `test_C2_…`, `test_C3_…` | EXECUTED |
| 4-D…G score / recommendation / missing items / summary | fields do not exist → `test_D_E_F_G_…` proves extras are rejected (6 names) | EXECUTED (N/A property) |
| 4-H extra / missing fields; I duplicates; J wrong digest; K wrong policy; L malformed leader results (9) | `test_H_…`, `test_I_…`, `test_J_…`, `test_K_…`, `test_L_…` | EXECUTED |
| 4 control | `test_control_identical_leader_and_validator_agree` | EXECUTED |
| 4 forged leader proposals refused before any LLM work (16 cases, 0 LLM calls each) | `test_leader_proposals_the_validator_must_refuse_before_any_llm_work` | EXECUTED |
| 5 Score / threshold | no score exists; 0↔1 boundary covered by A/A′ | N/A |
| 6 Source integrity | `test_J_…`, `test_F02_…`, `direct/test_source_guards` | EXECUTED |
| 7 Record identity / concurrency | `test_audit_records.py` (9 tests) | EXECUTED |
| 8 State machine | records tests + `test_11_…` | EXECUTED (Direct) |
| 9 Failure injection cases 1-11 | `test_audit_failures.py` (11 tests + params) | EXECUTED |
| 9 Failure injection 12 (network UNDETERMINED) | Studio | **NOT EXECUTED** |
| 9 real-executor behaviour of validator exception and post-consensus failure | EXP1, EXP2 (`audit_real_check.py`) | EXECUTED (harness, fake provider) |
| 10 Prompt injection (16 inputs from the audit prompt, confusable quote, signature) | `test_audit_injection.py` | EXECUTED (structure + obeying mock) |
| 10 Real model injection behaviour | Studio with a real model | **NOT EXECUTED** |
| 11 Resource exhaustion (11 hostile inputs, max inputs, model output limits, AST loop check, length-before-scan) | `test_audit_resources.py` | EXECUTED |
| 12 External data | no web access in contract | N/A |
| 13 Storage | public storage note, record tests, `test_N1_…`, `test_F02_…` | EXECUTED |
| 14 Permissions | `test_owner_spoofing_…`, `test_no_privileged_role_or_configuration_surface` | EXECUTED |
| 15 Direct Mode suite (existing) | `tests/direct` (365) | EXECUTED |
| 15 Direct with strict mocks | `$S/plug/strict_plugin.py` on the existing suite | EXECUTED (363 pass + 4 intentional negative-test warnings) |
| 15 Mutation of the audit suite | 16 validator/canonicalization mutants | EXECUTED (all killed after the fix) |
| 15 Mutation of the dev suite | `tools/mutation_runner.py` (64 mutants) | EXECUTED earlier (63 killed, 1 equivalent survivor) |
| 15 Studio consensus (leader + validators, UNDETERMINED, rotation, appeal) | `tests/integration/test_reviewguard_studio.py` template | **NOT EXECUTED** |
| 16 Independent second-pass review | read-only subagent: 33 mutants, 150-case fuzz, findings review | EXECUTED (report summarised in AUDIT_FINDINGS.md) |
| 18 Dependency audit | `pip-audit -r requirements.txt` | EXECUTED (no known vulnerabilities) |
| 18 Deployment match | no deployment | NOT VERIFIABLE |

## Proposed (not run)
1. Studio: submit → evaluate with ≥ 3 validators and a real LLM; run the same review 20× to measure quote/offset variance (F-01, F-04).
2. Studio: leader provider outage; validator provider outage; confirm the transaction ends not-ACCEPTED with execution result not FINISHED_WITH_RETURN
   (a v0.6 success needs status ACCEPTED/FINALIZED **and** execution result FINISHED_WITH_RETURN).
3. Studio: record state after a Disagree / UNDETERMINED (INV-13, INV-15, F-03).
4. Studio: confirm validator crash → Disagree (F-04).
5. Real-model injection corpus (the 16 inputs + hidden-character payloads from N-1).
6. If the contract is changed: flip the N-1 tests, add tests for the reordered writes (F-03), and a reply-size test with escaped CJK (N-4).
