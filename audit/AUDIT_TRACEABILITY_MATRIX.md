# AUDIT_TRACEABILITY_MATRIX

Requirement (audit prompt section / invariant) → code → executed test → finding. "—" = none. Lines are in `contracts/ReviewGuard.py` (SHA-256 `007862c0…cd59a`).

| Requirement | Code | Executed evidence | Findings |
|---|---|---|---|
| §3 validator receives leader result; INV-01/02 | 428-432 | `test_control_…`, `test_2_3_4_5_…`, `test_6_…`; EXP1 | F-04, F-05 |
| §3/§4 complete verification; INV-03/04/05 | 431-436, `_canonicalize` 206-260, `_canonical_json` 190 | A, A′, B, C, C2, C3, H, I, L; mutants `compares_only_state`, `validator_always_true`, `no_independent_rerun`, `skips_leader_canonicalize` | F-01 |
| §3.3 decision-relevant fields (see table below) | 446-450 | `test_stored_object_is_the_agreed…` | F-02 |
| §5 scores/thresholds; INV-08 | `_derive_classification` 198 | A, A′ boundary | N/A |
| §6 source integrity; INV-09 | 387, 417-419, 206-260 | J, `direct/test_source_guards`, F02 test | F-02 |
| INV-10 policy | 27, 262, 413 | K | — |
| §7 record identity; INV-11/12 | 186, 373-395, 398-420, 452-500 | `test_audit_records.py` (9) | F-06, F-07 |
| §8 state machine | `STATE_*`, 410-412, 450 | records tests, `test_11_…` | F-03 |
| §9 failure injection; INV-13/14/15 | 422-450 | `test_audit_failures.py`, EXP1, EXP2 | F-03, F-04 |
| §10 injection; INV-17 | 62, 262, 306-356 | `test_audit_injection.py` (18) | F-01, N-1 |
| §11 resources; INV-16 | 157-174, 273-300 | `test_audit_resources.py` (26) | N-4, F-10 |
| §12 external data; INV-19 | none | — | N/A |
| §13 storage | 88-101, 367-370 | records tests, public-storage test | F-02, F-06 |
| §14 permissions | 398-408 | owner-spoofing, no-privileged-surface tests | — |
| §15 Studio testing | — | template only, **NOT EXECUTED** | — |
| §16 second review | — | subagent report (AUDIT_FINDINGS.md) | N-1, N-4, F-10 |
| §18 deployment match; INV-20 | — | none | NOT VERIFIABLE |

## Decision-relevant field inventory (§3.3)
| Field | Producer | Verified by validator? | Re-verified after consensus / on read |
|---|---|---|---|
| `assessment_state` | model, validated | yes (full canonical equality) | `_canonicalize` (post-consensus), `get_review` |
| `findings[].reason_code` | model | yes | yes |
| `findings[].quote` | model | yes; must be in text, first occurrence | yes |
| `findings[].start_offset/end_offset` | **contract** derives | yes | yes |
| `source_sha256` | contract | yes (must equal digest) | yes |
| `policy_version` | contract | yes | yes |
| `classification` | **contract** derives | derived, never accepted | re-derived on read |
| `result_hash` | contract | derived | recomputed on read |
| `subject` | submitter | **not committed** (F-02) | not verified |
| score / recommendation / missing items / summary | do not exist | extras rejected | — |
