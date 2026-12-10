# ReviewGuard — Verification report

Date: 2026-12-09 (UTC). Artifact: `contracts/ReviewGuard.py`, 516 lines,
**SHA-256 `007862c043a24a018a064897dfa3f50c653fbdb14bdf8be5e2a04bbd0eecd59a`**.
Nothing was deployed. No private key, seed phrase or wallet was used or requested.

## 0. Verdict

| Question | Answer |
|---|---|
| Contract logic correct under Direct Mode and on the real GenVM executor with a scripted provider? | **VERIFIED** (365 + 36 checks, mutation 63/64, see below) |
| Ready for a Studio test by its author? | **Yes**, using the commands in section 6 |
| Ready for any public or production deployment? | **NOT READY.** No Studio run, no multi-validator consensus, no real-model liveness measurement (residual risks R-01 and R-02 are open). The contract is not claimed to be perfectly secure. |

## 1. Environment

Python 3.13.18; pytest 9.2.0; genlayer-test 0.30.0 (Direct Mode); genlayer-py 0.19.0; genvm-linter 0.11.1rc2
(run with `GENVM_VERSION=v0.6.0-rc14` to avoid a GitHub API 403); real engine: GenVM executor, manager and LLM module
`v0.6.0-rc14` running the v0.4 runner `py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0`;
LLM provider = scripted local fake. Studio v0.123 was **not** contacted.

## 2. Results by layer

| Layer | Command | Result | Status |
|---|---|---|---|
| Linter | `genvm-lint check contracts/ReviewGuard.py` | Validation passed (ReviewGuard, 4 methods: 2 view, 2 write). **Lint reported 2 diagnostics** (below). | **PARTIAL** — see note |
| Direct Mode | `python -m pytest tests/direct -q -p no:cacheprovider` | **365 passed**, 0 failed (adversarial 83, claims 7, consensus 84, hardening 24, schema 102, source guards 5, submit 60) | VERIFIED |
| Real engine | `python tools/real_engine/reviewguard_check.py` | **36/36** checks, exit 0 | VERIFIED (fake provider only) |
| Mutation, Direct | `python tools/mutation_runner.py contracts/ReviewGuard.py tools/mutants_reviewguard.py` | 64 mutants, **63 killed, 1 survived** (equivalent). Run in two segments because a pause stopped the first; the mutant that survived the first segment's tests was re-run after its test was added and killed. | VERIFIED |
| Mutation, real engine | `RG_CONTRACT=<mutant> reviewguard_check.py` | 15 selected mutants, 14 run against an earlier revision of the contract (before the hardening round) and `run_nondet_unsandboxed` on the final one: 11 killed; 4 survive (below). Only `run_nondet_unsandboxed` was re-run on the final contract (survives, as expected). | PARTIAL |
| Independent review | separate read-only subagent with an adversarial brief | no forgery path found; 3 MEDIUM, several LOW; dispositions in section 4 | DONE |
| Studio / network | `tests/integration/test_reviewguard_studio.py` | never run | **NOT EXECUTED** |

**Linter note.** The two diagnostics are `line 360: gl.nondet.* call in '_run_assessment' not reachable from equivalence
principle block` and `line 88: Class 'Review' used in storage needs @allow_storage decorator`. I classify them as false positives:
`_run_assessment` is only called from `leader_fn` and `validator_fn` inside `run_nondet_default` (the linter does not follow
calls through a helper), and `Review` does carry `@gl.storage.allow`, which is the v0.4 spelling (this linter looks for
the older name). Evidence: the real executor loads the contract, answers `#get-schema` and runs every scenario. This is my
analysis, not a clean lint: the lint command itself still reports a failure.

## 3. Mutation survivors (all explained)

| Mutant | Layer | Why it survives | Assessment |
|---|---|---|---|
| `skip_evidence_substring_check` (Direct) | Direct | `text.find(quote)==start` plus equal lengths already imply `text[s:e]==quote` | equivalent; kept as defence in depth |
| `validator_accepts_leader_error` (real engine) | real | the harness cannot hand a validator a failed-leader value | covered in Direct (`test_leader_error_is_never_agreed_with`, `test_validator_function_rejects_any_non_return_result`) |
| `no_post_consensus_canonicalize`, `skip_first_occurrence_rule` (real engine) | real | need forged leader data | covered in Direct (forged-consensus and non-canonical offset tests) |
| `run_nondet_unsandboxed` (real engine) | real | the sandbox difference is not observable by these scenarios | killed in Direct by `test_only_the_sandboxed_nondet_api_and_no_legacy_names` |

Real-engine mutation was not repeated for all 15 on the final contract: those results predate the hardening round
(only `get_review` and the character filter changed, neither of which those mutants touch). This is reported rather than hidden.

## 4. Independent review: findings and disposition

| # | Severity (reviewer) | Finding | Disposition |
|---|---|---|---|
| 1 | MEDIUM | An obedient model can be steered by injected text; the LLM alone decides NO_CLEAR_SIGNAL / INSUFFICIENT | **Accepted residual risk R-01**, documented; optional deterministic floors described, not implemented |
| 2 | MEDIUM | Subject could carry a valid marker via U+2028/2029 (confirmed) | **Fixed** (line/paragraph separators rejected) + tests |
| 3 | MEDIUM | Tag characters, zero-width characters, BOM, noncharacters accepted (confirmed) | **Fixed** (rejected; ZWJ/ZWNJ deliberately allowed for emoji) + 17 parametrised tests |
| 4 | LOW–MEDIUM | Strict equality may rarely hold across real models | **Accepted R-02**; needs Studio measurement |
| 5 | LOW | Verdict shopping by resubmitting under new nonces | **Accepted R-03** |
| 6 | LOW | Quote need not support its reason code | **Accepted R-04** |
| 7 | LOW | `get_review` re-checked classification only | **Fixed**: digest, evidence, canonical form, classification and hash re-verified on read + 12 tests |
| 8–9 | INFO | type-confusion reverts without `[EXPECTED]`; code-point offsets | documented (R-07, R-05) |
| tests | — | validator test for "same start, different length" did not test what it claimed; whitespace-only quote, nonce-field check, stored format and non-ASCII hash untested | **Fixed**: tests corrected/added; matching mutants added and killed |

The reviewer did not run the real engine; its findings are Direct Mode and code-reading only.

## 5. Traceability matrix

| Requirement (master prompt) | Code | Test evidence | Status |
|---|---|---|---|
| One contract, no frontend/backend/second contract | `ReviewGuard.py` only | `test_source_guards::test_one_contract_class_with_an_undecorated_constructor` | VERIFIED |
| Exactly 3 classifications | `_derive_classification`, constants | `test_submit::test_policy_is_fixed_and_exposes_exactly_three_classifications`, `test_claims::test_the_contract_cannot_emit_a_verdict_outside_the_three_classifications` | VERIFIED (Direct) |
| Reason-code allowlist of 4 | `REASON_CODES`, `_canonicalize` | `test_schema::test_malformed_proposal_is_rejected`, real-engine `bad_code` | VERIFIED |
| Methods submit_review / evaluate_review / get_review | contract class (+ `get_policy`) | real-engine `#get-schema` lists exactly the four | VERIFIED |
| Records keyed by owner and nonce | `_record_key` | I-12, I-14 tests | VERIFIED |
| SHA-256 source binding | `_sha256_hex` | I-01 tests; in-engine SHA-256 = `hashlib` | VERIFIED |
| Validator verifies the complete result | `validator_fn` | I-03..I-06 tests | VERIFIED (Direct + real engine) |
| Fail-closed | `_llm_fail`, `validator_fn`, post-consensus check | I-10, I-19 tests | VERIFIED |
| Storage only after consensus | `evaluate_review` tail | I-11 tests | VERIFIED |
| Invariants I-01..I-20 | see `SECURITY_INVARIANTS.md` | per-invariant table | Direct VERIFIED for all 20; real engine for 16; **Studio 0/20** |
| Deliverables | the ten files requested | present | DONE |
| Studio-mode consensus tests | `tests/integration` | not run | **NOT EXECUTED** |

## 6. Studio test (NOT EXECUTED — for the author to run)

Prerequisites: a reachable Studio (or localnet) and an account configured in `.env` by you (this project never handles keys).
Since Studio v0.123 every deploy and write needs fees; the template estimates them.

```bash
RG_STUDIO_OWNER=0x<address of the signing account> gltest tests/integration/ -v -s --network studionet
```

Expected, if it works: `test_submit_evaluate_read` and `test_duplicate_nonce_and_unknown_review` pass; the evaluation may
legitimately end without consensus (state stays `SUBMITTED`) — that is the documented fail-closed behaviour (R-02), not a
defect. The template itself has never run and may need small fixes (fee helper names, account helper).

## 7. Limitations (not verified)

Real multi-validator consensus, leader rotation and UNDETERMINED handling, real-model variance and liveness, fees and
gas, Studio behaviour, behaviour of a model that obeys injected text (R-01), and the official documentation pages
themselves (see `OFFICIAL_SOURCES.md`: page fetches were mostly blocked; facts were verified against the SDK source and
the real executor instead). Real-engine runs use a scripted fake provider, so they show contract behaviour for given model
outputs, not model quality.

## 8. Reproduce

```bash
cd reviewguard; . <venv>/bin/activate; export GENVM_VERSION=v0.6.0-rc14
python -m pytest tests/direct -q -p no:cacheprovider                    # 365 passed
source .real-engine/env.sh && python tools/real_engine/services.py up --llm
python tools/real_engine/reviewguard_check.py                           # 36/36
python tools/real_engine/services.py down
python tools/mutation_runner.py contracts/ReviewGuard.py tools/mutants_reviewguard.py
sha256sum contracts/ReviewGuard.py                                      # must equal the hash at the top
```
