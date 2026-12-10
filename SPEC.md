# ReviewGuard — Specification (policy RG-POLICY-1)

One GenLayer Intelligent Contract (`contracts/ReviewGuard.py`, GenVM v0.4 runner `py-genlayer:kzybg95x…`).
It performs an **evidence-based textual assessment of one submitted review text under a fixed, contract-defined policy**.

## 1. What the contract does and does not claim

It reports whether the text shows any of four *textual indicators*, each backed by an exact quote from the text.
It **never** claims that a review is fake or authentic, that a purchase happened, who wrote it, or that accounts are
related (invariants I-17, I-18). Every response carries this notice verbatim:

> Textual indicators under a fixed policy only. This is NOT proof that a review is fake or authentic, that a purchase
> occurred, who wrote it, or that accounts are related.

There is no web access, no score, no confidence value and no cross-review comparison.

## 2. Public interface

| Method | Kind | Purpose |
|---|---|---|
| `submit_review(subject, nonce, text) -> str` | write, deterministic | Validate, hash and store one review. Returns the record key. Never calls an LLM. |
| `evaluate_review(owner, nonce) -> None` | write, non-deterministic | Owner-only. Runs the assessment under validator consensus and then stores the result. |
| `get_review(owner, nonce) -> dict` | view | Returns the record (or `{"found": false, ...}`). |
| `get_policy() -> dict` | view | Returns policy version, reason codes, classifications and limits. |

The constructor takes no arguments and is not public. No method accepts a prompt, a policy, a threshold or a model.

## 3. Identity of a record

`key = owner_checksum_hex + ":" + nonce`, where `owner` is `gl.message.sender_address` (checksum form, 42 characters)
and `nonce` is 1–64 characters of `[A-Za-z0-9_-]`. A nonce is unique per owner and can never be reused or overwritten.
Different owners may use the same nonce; they are different records. Lookup accepts the owner in any hex case and
resolves it to the checksum form.

## 4. Input limits (all enforced before any expensive work)

| Input | Limit |
|---|---|
| review text | 1–2000 characters **and** ≤ 4000 UTF-8 bytes; not blank; no control characters other than `\n \r \t`; no C1 controls, DEL or bidi override/isolate characters. The length check runs first, in O(1). |
| subject | 3–120 characters, not blank, no control or bidi characters |
| nonce | 1–64 characters in `[A-Za-z0-9_-]` |
| quote (inside a finding) | 8–200 characters |
| model reply | ≤ 4000 characters, JSON nesting depth ≤ 4 (checked before parsing), no duplicate keys |
| findings | ≤ 4, at most one per reason code |

## 5. Result model

LLM output (text mode, parsed by the contract) is only:

```json
{"assessment_state": "ASSESSABLE|INSUFFICIENT", "findings": [{"reason_code": "...", "quote": "..."}]}
```

The contract builds the **canonical complete result**:

```json
{"assessment_state": "...", "policy_version": "RG-POLICY-1", "source_sha256": "<64 hex>",
 "findings": [{"reason_code": "...", "start_offset": 0, "end_offset": 0, "quote": "..."}]}
```

* `reason_code` ∈ {`INTERNAL_CONTRADICTION`, `PROMOTIONAL_CONTENT`, `SPAM_LIKE_CONTENT`, `OFF_TOPIC_CONTENT`}.
* Offsets are **Unicode code-point indices** derived by the contract as the **first occurrence** of the quote; the model
  never supplies them. Every finding must satisfy `text[start:end] == quote` and `text.find(quote) == start`.
* `INSUFFICIENT` requires zero findings.
* Findings are sorted by `(reason_code, start, end, quote)` so that order never matters.
* `source_sha256` = SHA-256 of the exact UTF-8 bytes of the stored text (integrity commitment, not proof of anything else).
* `result_hash` = SHA-256 of the canonical JSON (`sort_keys`, compact separators, ASCII) of the complete result.

### Classification (derived by the contract, never accepted from a model)

| assessment_state | findings | classification |
|---|---|---|
| INSUFFICIENT | 0 | `INSUFFICIENT_CONTEXT` |
| ASSESSABLE | 0 | `NO_CLEAR_SIGNAL` |
| ASSESSABLE | ≥ 1 | `SUSPICIOUS_INDICATORS` |

`NO_CLEAR_SIGNAL` means only that the fixed policy found nothing clear; it is not a statement of authenticity.

## 6. Policy

`POLICY_TEXT` is a constant in the contract. The prompt is:
`REVIEWGUARD-ASSESS <version>` + policy + `SUBJECT_JSON[<digest16>]: <json string>` + `REVIEW_JSON[<digest16>]: <json string>`
+ a closing instruction. Subject and review appear only as single JSON string literals (all newlines and quotes escaped),
labelled by a marker derived from the review's own SHA-256. Each record stores the policy version used at submission;
evaluation refuses a record whose version this contract does not support.

## 7. Evaluation protocol

1. `evaluate_review` checks, in order: owner argument valid, nonce valid, **caller is the owner** (`NOT_OWNER`),
   record exists (`NOT_FOUND`), key/owner/nonce consistent (`RECORD_INCONSISTENT`), state is `SUBMITTED`
   (`ALREADY_EVALUATED`), policy supported (`POLICY_UNSUPPORTED`), stored digest equals SHA-256 of the stored text
   (`SOURCE_MISMATCH`). Nothing is written during these checks.
2. Text, subject, digest and prompt are frozen into plain local values before the non-deterministic block.
3. `gl.vm.run_nondet_default(leader_fn, validator_fn)` (v0.4: validator runs sandboxed; the plain `run_nondet` is not used).
   * **Leader**: asks the LLM, parses strictly, derives offsets, canonicalises. Any failure raises `[LLM_ERROR] <code>`
     (the leader transaction fails; no value is produced).
   * **Validator**: refuses unless the leader returned a value; canonicalises the **complete** leader result
     (full schema, evidence, digest, policy); independently reruns the same frozen prompt; returns `True` only when the
     two canonical JSON strings are **identical**. Any inability to verify or reproduce returns `False`. There is no
     tolerance, no score and no status-only comparison.
4. After consensus the agreed value is canonicalised **again**; if unusable the call fails (`EVALUATION_UNUSABLE`).
   Only then are `assessment_state`, `classification`, `findings`, `result_hash` and `state = EVALUATED` written.
5. A failed evaluation writes nothing; the record stays `SUBMITTED` and may be evaluated again by its owner.
   An `EVALUATED` record is immutable.

## 8. Errors

Business rules revert with `[EXPECTED] CODE`: `BAD_NONCE, BAD_SUBJECT, TEXT_TOO_LONG, TEXT_EMPTY, TEXT_BAD_ENCODING,
TEXT_TOO_LARGE, TEXT_FORBIDDEN_CHARS, NONCE_USED, BAD_OWNER, NOT_OWNER, NOT_FOUND, RECORD_INCONSISTENT,
ALREADY_EVALUATED, POLICY_UNSUPPORTED, SOURCE_MISMATCH, EVALUATION_UNUSABLE`.
Model or output failures revert the leader with `[LLM_ERROR] CODE` (e.g. `NOT_JSON`, `QUOTE_NOT_IN_SOURCE`, `LLM_KEYS`).

## 9. Decisions taken without asking (documented, reversible)

1. The LLM returns only `(reason_code, quote)`; offsets are derived. This keeps full verification of offsets while
   removing the commonest cause of validator disagreement (models miscounting characters).
2. At most one finding per reason code.
3. Text mode with a strict custom parser rather than the SDK JSON mode, so that a malformed reply is a fail-closed
   error under our own control. JSON mode was probed on the real engine and works; it is not needed.
4. Classification is stored for convenience but is re-derived and cross-checked on every read (`RECORD_INCONSISTENT`).
5. Review limits (2000 chars / 4000 bytes) are conservative values chosen for bounded prompts; they are constants.

## 10. Out of scope

Frontend, backend, indexer, a second contract, token or fee logic, web evidence, reputation, any cross-record analysis.
