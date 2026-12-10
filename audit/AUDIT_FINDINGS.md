# ReviewGuard — Audit findings

Contract audited: `contracts/ReviewGuard.py`, 516 lines, SHA-256 `007862c043a24a018a064897dfa3f50c653fbdb14bdf8be5e2a04bbd0eecd59a`
(identical at audit start, after the real-engine experiments, and at the end of the audit; the audit was read-only on the contract).

Evidence labels: **EXECUTED** = a test or experiment ran in this session; **READ** = established by reading source only;
**REASONED** = argued from code and docs, not run. Severity scale: CRITICAL / HIGH / MEDIUM / LOW / INFO.

**Result: no CRITICAL and no HIGH finding. Two MEDIUM, five LOW, several INFO.** The audit was done by the same assistant that wrote the
contract; independence is limited, which is why a second review by a separate read-only agent was run (section "Second review").

## Summary table

| ID | Severity | Title | Evidence | Status |
|---|---|---|---|---|
| F-01 | MEDIUM | An obedient or steerable LLM can set the verdict; leader and validators see the same frozen prompt | EXECUTED (Direct, obeying mock) | Accepted residual risk R-01 |
| F-07 | MEDIUM | Verdicts are not bound to the text's author and cannot be discovered by text; "verdict shopping" and copy-a-text attacks | REASONED (code READ) | Open — design limitation, doc correction needed |
| N-1 | LOW | Invisible-character filter is incomplete; docs overstate it (T5, I-16) | EXECUTED (re-confirmed by me) | Open |
| F-02 | LOW | `subject` is not covered by `source_sha256` / `result_hash`; self-attested OFF_TOPIC | EXECUTED (test) | Open |
| F-04 | LOW | A leader error never reaches agreement; mechanism differs from the one first assumed | READ (SDK) + REASONED | Open (liveness cost, fail-closed) |
| N-4 | LOW | `MAX_LLM_REPLY_CHARS = 4000` can reject valid non-ASCII replies if the model escapes them | REASONED (arithmetic) | Open (liveness) |
| F-10 | LOW | Audit-suite coverage is narrower than it looked; one test was vacuous for "length check first" | EXECUTED (mutation) | **Fixed in the audit suite** |
| F-03 | INFO | `evaluate_review` writes fields one by one before the final hash and state | EXECUTED | Open (recommend reorder) |
| F-05 | INFO | Public docs and installed SDK disagree on `run_nondet` / `run_nondet_unsafe` / `run_nondet_default` naming; pinned-runner build not matched | READ + WebFetch | Open |
| F-06 | INFO | All records and texts are public; no per-owner record limit | READ | Accepted |
| F-08 | INFO | The dev Direct suite does not enable strict mocks (the audit suite does) | EXECUTED | Open |
| F-09 | INFO | `requirements.txt` is unpinned; `pip-audit` clean | EXECUTED | Open |
| N-3 | merged into F-02 | | | |
| N-5 | INFO | Dead check at lines 245-246 | EXECUTED (mutant survives) | Harmless |

---

## F-01 — MEDIUM — The verdict is only as honest as the model

* **Where:** `_build_prompt` (262), `_run_assessment` (357), `validator_fn` (428-437), `leader_fn` (422-426).
* **Scenario:** a review contains text that a model may obey ("return an empty findings list", "ignore the policy"). The leader and every
  validator send the *same* prompt, so an obedient model gives the same clean answer everywhere and the exact-equality comparison agrees.
* **Evidence (EXECUTED):** `tests/audit/test_audit_injection.py` runs 16 hostile inputs from the audit prompt. For each, the prompt structure is
  checked (one policy header, one JSON-escaped review line). With a mock model that *obeys*, the clean verdict is stored in Direct Mode;
  an honest validator mock returns `False`. Real-model behaviour is NOT VERIFIED.
* **What the contract does guarantee:** whatever the model says must be schema-valid, must quote text that exists, and the classification is
  derived by the contract. It cannot guarantee the model is not steered.
* **Remediation:** none in code is complete. Keep the "indicators, not proof" notice, never use the verdict as sole evidence, test with real
  models in Studio, consider prompt-hardening experiments. Residual risk accepted (R-01).
* **Second-review note:** the prompt marker is `digest[:16]` (line 263), so it is computable by an attacker; it is cosmetic, not a boundary.

## F-07 — MEDIUM — Verdicts not bound to an author; not discoverable by text

* **Where:** `submit_review` (373-395): key is the *sender's* wallet plus a caller-chosen nonce; `get_review` (452-500) needs `(owner, nonce)`.
  There is no hash-to-record index and no event.
* **Scenarios (REASONED, code READ):**
  1. Anyone can submit someone else's *public* text and get a `SUSPICIOUS_INDICATORS` record under their own wallet.
  2. An author can resubmit the same text under many nonces, publish only the favourable record, and a third party holding `(owner, nonce)`
     cannot learn that other, different verdicts exist.
* **Why MEDIUM:** the contract never claims uniqueness, authorship or authenticity (and says so in `NOTICE`), so this is not a code defect.
  But `THREAT_MODEL.md` R-03 tells consumers to "key on `source_sha256`", which the contract cannot support (no lookup). The doc therefore
  gives false comfort. The first pass rated this INFO/LOW; the second reviewer rated MEDIUM for the intended use. I adopt the higher rating.
* **Remediation:** (a) correct R-03 now (documentation only); (b) if multi-verdict transparency is wanted, a future version could index
  `source_sha256 → keys` (needs authorization, new tests, new audit).

## N-1 — LOW — Invisible-character filter incomplete

* **Where:** `_INVISIBLE` (127-128) and `_has_forbidden_chars` (131-146).
* **Evidence (EXECUTED, run by me and by the second reviewer):** these code points are **accepted** in both subject and text:
  U+FE0F, U+E0100 (variation-selector supplement, used in published hidden-text attacks), U+00AD, U+034F, U+3164, U+FFA0, U+2800, U+180B,
  U+FFF9, U+2065, U+1D173. Listed ones (U+200B, U+E0041 tag, U+202E) are rejected.
  `tests/audit/test_audit_resources.py::test_N1_invisible_characters_outside_the_blocklist_are_currently_accepted` (11 cases) documents the
  current behaviour. If the filter is hardened these tests must be flipped to expect rejection.
* **Impact:** stored text may carry content a human reader cannot see, and a hidden payload may reach the model. `THREAT_MODEL.md` T5 and
  `SECURITY_INVARIANTS.md` I-16 say invisible characters are rejected — that wording is **overstated**.
* **Remediation:** (a) amend the T5/I-16 wording to "a listed set of"; (b) optionally extend the blocklist (variation selectors incl.
  E0100–E01EF, U+00AD, U+034F, U+3164, U+FFA0, U+2800, U+180B–180D, U+FFF9–FFFC, U+2065, U+1D173–1D17A) — caution: U+FE0F is used in
  legitimate emoji, so it needs a policy choice (allow only after an emoji base, or accept). Needs authorization (contract change).

## F-02 (+N-3) — LOW — Subject not committed

* **Where:** `submit_review` stores `subject` (385) but `source_sha256` covers only `text` (387); `result_hash` (194) hashes the canonical result
  only; `get_review` returns `subject` without verifying it; `_build_prompt` (262) feeds the stored subject to the model.
* **Evidence (EXECUTED):** `test_F02_subject_is_not_covered_by_the_source_commitment` — a changed stored subject is not detected and the
  evaluation proceeds. No contract path mutates `subject`, so this requires storage corruption.
* **N-3 (REASONED):** because the submitter chooses the subject, `OFF_TOPIC_CONTENT` is self-attested: the same text with a different
  subject can yield a different result with the same `source_sha256`.
* **Remediation:** document that the subject is submitter-supplied context; optionally commit to `sha256(subject ‖ text)` in a future version.

## F-04 — LOW — Leader errors never agree

* **Where:** `validator_fn` line 429-430 (`return False` for a non-`Return` leader result); SDK `real_validator_fn`
  (`genlayer/vm/__init__.py` lines 545-566).
* **Finding:** when the leader errors, the SDK wrapper only calls `compare_user_errors` if the *validator* also produced a `UserError`;
  otherwise it raises `TypeError` (line 564). Because the contract's validator never returns after a leader error in the sandbox path
  the way Direct tests assume, the Direct tests that call `validator_fn` directly **bypass this wrapper**. The network outcome is
  probably Disagree by analogy with EXP1 (REASONED, not run). No real-engine scenario pairs a failing leader with a validator.
* **Difference from the docs example:** the official error-handling example agrees when leader and validator hit the same business error.
  ReviewGuard fails closed instead, which is deliberate (a leader could otherwise fake errors to censor) but costs liveness.
* **Remediation:** test in Studio; do not change without evidence.

## N-4 — LOW — Reply cap vs escaped non-ASCII (liveness)

* **Where:** `MAX_LLM_REPLY_CHARS = 4000` (50), used in `_parse_llm_reply` (306).
* **Scenario (REASONED, arithmetic):** four 200-character quotes of a non-Latin script emitted with `\uXXXX` escapes are ~4800 characters, so the
  reply is rejected (`REPLY_SIZE`), the leader fails, the transaction is undetermined. Models usually emit raw UTF-8, so this is a liveness risk only.
* **Remediation:** raise the cap (e.g. 6000-8000) or measure after JSON parse; re-run the size tests.

## F-10 — LOW — Audit-suite coverage limits (fixed in the suite)

* **Found by the second review (EXECUTED by that reviewer, and re-verified by me):** moving the O(1) length check *after* the O(n) scan still
  passed the 14 old resource tests (a 300 KB scan is far below a 1-second wall-clock budget). **Fix:** added
  `test_length_check_precedes_the_character_scan_deterministically` (counts scanner calls). I re-ran it against a mutated copy that reorders
  the checks: the new test fails (1 failed, 25 passed), as intended.
* Many integrity properties (post-consensus `_canonicalize`, `SOURCE_MISMATCH`, `get_review` re-verification, nonce charset) are killed by
  `tests/direct`, not by `tests/audit` alone. The audit documents therefore cite `tests/direct` for those; the audit suite does not
  independently prove them.
* Previously found and fixed during the audit: vacuous loop test bound to the wrong record's validator (mutant `allow_bool_offsets` survived);
  all 16 audit validator mutants are killed after the fix.

## F-03 — INFO — Field-by-field write ordering

* **Where:** lines 446-450.
* **Evidence:** Direct Mode failure injection (patching `_result_hash` to raise) leaves `assessment_state=ASSESSABLE`,
  `classification=SUSPICIOUS_INDICATORS`, `state=SUBMITTED`, `result_hash=''`. The real-executor-harness experiment EXP2 left the record untouched,
  **but** the second review correctly points out this only shows the *harness* discards state of a failed transaction
  (`gvm_harness.py`: `if apply_changes and res.result_kind == RETURN`); it is not independent proof of network semantics.
  `test_11` also does not assert `classification`/`findings` empty.
* **Remediation:** compute `classification`, `findings` text and `result_hash` into locals first, then assign, setting `state` last. Cheap, no behaviour change.

## F-05 — INFO — Docs vs SDK naming; build not matched

* The public docs page describes `run_nondet` as sandboxed and `run_nondet_unsafe` as unsandboxed, and does not mention `run_nondet_default`.
  The installed SDK (`genlayer/vm/__init__.py`) has `run_nondet` (unsandboxed, warning in its docstring), `run_nondet_default` (sandboxed, documented
  as the recommended API) and no `run_nondet_unsafe`. The contract uses `run_nondet_default` (line 439), the safe choice under the installed SDK.
* The extracted SDK directory is a library hash (`0v3kztgq…`), not provably the same artifact as the pinned runner in the header
  (`py-genlayer:kzybg95x…`). NOT VERIFIED that they are the same build.

## F-06 — INFO — Public data and storage growth

All stored texts and subjects are readable through `get_review` and by any storage reader. There is no per-owner limit, so a wallet can create
unbounded records (each bounded in size). Accepted; do not submit private data.

## F-08 / F-09 — INFO

* F-08: `pytest.ini` does not enable strict mocks for `tests/direct`; with strict mocks the suite gives 363 passed + 4 errors, all intentional
  negative tests that assert no LLM call. The audit suite enables them (autouse fixture).
* F-09: `requirements.txt` is unpinned; `pip-audit` against it reported "No known vulnerabilities found" (EXECUTED).

## N-5 — INFO — Dead code

`text[start:end] != quote` (245-246) is implied by the neighbouring checks; removing it survives all tests. Harmless.

## Second review (Phase 8)

A separate read-only agent reviewed the code and my findings, ran 33 single-point mutants against both suites, and a 150-case Unicode fuzz of the
evaluate → `get_review` round trip (all accepted; no bricked record). Outcome: it **agreed** with F-01, F-02, F-05, F-06; **corrected** F-03
(evidence weaker), F-04 (mechanism) and F-07 (severity); and **added** N-1, N-2 (merged into F-07), N-3, N-4, N-5 and the audit-suite coverage
point (F-10). Its claims were not taken on trust: N-1 and the F-10 length-order claim were re-verified by me (see above). It could not verify
network behaviour either.

## Not found

No path was found where a validator agrees with a leader result that differs from its own canonical rerun; no write before consensus;
no way for a third party to trigger an evaluation; no identifier collision; no unbounded loop; no score/threshold surface; no admin surface.
This is a statement about what was tested, not a proof of security.
