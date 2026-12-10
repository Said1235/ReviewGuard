# ReviewGuard — Test plan

Three layers, each with a different blind spot. A property counts as verified only for the layers that actually ran.

| Layer | Tool | What it proves | What it cannot prove |
|---|---|---|---|
| 1. Direct Mode | `pytest tests/direct` (genlayer-test 0.30.0 Direct Mode, in-process) | contract logic, schema, canonicalisation, validator function behaviour with scripted leader/validator inputs, storage effects | validator sandbox, real consensus, leader rotation, undetermined results, real LLMs, fees |
| 2. Real engine | `tools/real_engine/reviewguard_check.py` (real GenVM executor + manager + LLM module, **fake provider**) | contract loads on the real runtime, `#get-schema`, in-engine SHA-256, sandboxed validator, leader failure modes, disagreement signalling, the real prompt sent | multi-validator consensus, real model variance, network, fees |
| 3. Studio / network | `tests/integration` (template, gltest) | would show end-to-end behaviour with real validators and models | **NOT EXECUTED** (no Studio access in this session) |
| 4. Mutation | `tools/mutation_runner.py` + `tools/mutants_reviewguard.py` | the Direct suite fails when a security property is removed from the code | equivalent mutants cannot be killed (listed in the report) |
| 5. Independent review | separate read-only subagent, adversarial brief | blind spots of the author | not a formal audit |

## Direct Mode files

| File | Covers |
|---|---|
| `test_submit.py` | constructor, policy, valid submission, Unicode, every limit and boundary, forbidden characters, duplicate nonce, cross-owner nonce, overlapping submissions, owner resolution, hostile 300 KB input, repetitive max-size inputs |
| `test_schema.py` | valid result shapes, ~40 malformed proposals, quote bounds, code-point offsets, first-occurrence rule, LLM reply parsing (fences, depth, duplicate keys, size), classification derivation |
| `test_consensus.py` | successful consensus and stored result, validator agree/disagree on every decision-bearing field, tampered leader proposals, data flow, fail-closed lifecycle and retry, authorization, isolation, immutability, storage tamper, no web |
| `test_adversarial.py` | 19 hostile payloads (prompt structure, stored record, forged model replies), derived marker, inert subject, signature check, invisible/tag/line-separator characters |
| `test_claims.py` | I-17 and I-18 |
| `test_hardening.py` | tests added after mutation analysis and the independent review |
| `test_source_guards.py` | header parse, no BOM/CRLF, no unsandboxed API or legacy names |

`conftest.py` holds the fixed LLM mock (genlayer-test 0.30.0 mishandles JSON-valued mocks), the deploy fixture
(`check_pickling=True`) and a spy on `exec_prompt`.

## Real-engine scenarios (36 checks)

deploy + schema; submit stores SUBMITTED with in-engine SHA-256; duplicate nonce; oversize and byte-oversize review;
leader promo / clean / insufficient; independent hash recomputation; finding order independence; Unicode evidence offsets;
Unicode SHA-256 equality; 7 leader failure modes (garbage, empty, quote missing, bad code, extra keys, chatty reply,
insufficient-with-findings); retry after failure; validator agree (identical and fenced); 8 validator disagreements;
non-owner; second evaluation; unknown nonce; cross-owner nonce; hostile review prompt structure and result.

## Not planned or not possible here

Gas/fee measurement, performance with real models, behaviour with several real validators, Studio deployment.
Commands to run a Studio integration test are in `VERIFICATION_REPORT.md` and are marked NOT EXECUTED.

## Pass criteria

All Direct tests pass; real-engine script exits 0; every mutant killed or explicitly justified as equivalent;
no CRITICAL/HIGH finding open from the independent review. Anything else is reported as NOT READY or NOT VERIFIED.
