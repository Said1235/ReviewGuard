# ReviewGuard — Architecture

Single contract, no other component. See `SPEC.md` for behaviour and `SECURITY_INVARIANTS.md` for guarantees.

## 1. Layering inside `contracts/ReviewGuard.py`

```
header (runner pin)  ->  constants (policy, limits, reason codes)  ->  pure helpers  ->  contract class
```

| Layer | Functions | Property |
|---|---|---|
| Errors | `_fail` -> `[EXPECTED] CODE`; `_llm_fail` -> `[LLM_ERROR] CODE`; `_Reject` (internal) | business failure vs model failure are distinguishable |
| Input | `_validate_submission`, `_has_forbidden_chars`, `_check_nonce`, `_owner_hex`, `_record_key` | bounded, cheap checks first (length is tested before any scan) |
| Canonical result | `_canonicalize`, `_derive_classification`, `_canonical_json`, `_result_hash` | total, strict, deterministic; the only gate a result passes through |
| Prompt | `_build_prompt` | fixed policy; user data only as JSON string literals with a derived marker |
| Model reply | `_depth_exceeds`, `_no_duplicate_keys`, `_parse_llm_reply`, `_proposal_from_llm` | untrusted text -> closed schema; offsets derived here |
| Non-determinism | `_run_assessment`, `evaluate_review` (`leader_fn`, `validator_fn`) | leader proposes, validator re-derives and compares |
| Storage | `Review` dataclass in `TreeMap[str, Review]` | written only after consensus |

All helpers are module-level pure functions so that they can be unit-tested directly and so that no `self` access
happens inside the non-deterministic block (everything the block needs is frozen into locals first).

## 2. Data flow of `evaluate_review`

```
caller ──> checks (owner, exists, consistent, SUBMITTED, policy, digest)      [no writes]
          └─ freeze text, subject, digest, prompt
             └─ run_nondet_default
                  leader_fn:    exec_prompt -> parse -> derive offsets -> _canonicalize     fails => [LLM_ERROR]
                  validator_fn: leader is Return? -> _canonicalize(leader result)
                                -> same exec_prompt -> parse -> derive -> _canonicalize
                                -> canonical JSON equal?  (any problem => False)
             └─ _canonicalize(agreed result) again                         fails => EVALUATION_UNUSABLE
                └─ write assessment_state, classification, findings, result_hash, state=EVALUATED
```

`get_review` re-verifies an EVALUATED record on every read (digest, evidence at offsets, canonical order,
classification, hash) and refuses to serve one that fails (`RECORD_INCONSISTENT`).

## 3. Decisions and alternatives

| Decision | Alternative rejected | Reason |
|---|---|---|
| `run_nondet_default` (sandboxed) | `run_nondet` | validator must not be able to perform side effects; verified that `run_nondet` is the unsandboxed one |
| Model supplies quotes only; contract derives offsets | model supplies offsets | models miscount characters; deriving removes a major source of spurious disagreement without weakening verification |
| Strict equality of the complete canonical result | tolerance, scores, status-only | I-05..I-07; any tolerance would let different actionable results pass |
| Leader failure => error (not an "invalid" result) | storing a failed classification | a failure must never look like a classification (I-10); leaves record retryable (I-19) |
| Text mode + custom parser | SDK `response_format="json"` | fail-closed behaviour fully under contract control; duplicate keys, depth and size checks happen before parsing |
| Storing `classification` plus the canonical pieces | storing only the pieces | cheap reads; redundancy is cross-checked on every read |
| JSON string literal + derived marker for user data | free text delimiters | newlines and quotes cannot start a new prompt line; the marker cannot be pre-computed into the text itself |
| Invisible/tag/line-separator characters rejected | `ensure_ascii=True` in prompt | escaping would make non-English quotes hard for a model to copy back exactly (liveness) |
| Records keyed `owner:nonce`, no global "latest" | latest-result lookup | I-12, I-14 |

## 4. Known structural limits

* Verdicts rest on an LLM. The contract constrains the **shape** and the **evidence** of what the model says, not whether
  the model's judgement is correct, nor whether an obedient model could be steered by injected text (THREAT_MODEL R-01).
* Strict equality across independent validators may fail often with real models (R-02); this fails closed.
* The same text under different nonces gets independent verdicts (R-03).
* No Studio or multi-validator network run was performed (see `VERIFICATION_REPORT.md`).
