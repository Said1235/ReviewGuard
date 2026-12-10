# Official sources and how each fact was checked

Every claim is labelled **VERIFIED** (checked against code or a running component in this session),
**CORROBORATED** (consistent with search-result excerpts or the user's materials, page itself not read in full), or
**NOT VERIFIED**.

## Honest limitation about documentation access

Direct fetches of the official documentation pages from this sandbox were mostly blocked or returned truncated or empty
content (GitHub API rate limit, proxy refusals, one artifact link that never loaded). Therefore **no behaviour below
rests on a web page alone**: each technical fact was verified against the real SDK source, the real GenVM executor,
or the real test tooling. The pages are listed because they are the official references that the user's materials
point to and that the notes below were compared with.

## Official references (URLs seen in the user's materials / search results)

| Topic | Reference | Status |
|---|---|---|
| v0.4 Python SDK migration | https://sdk.genlayer.com/main/executors/v0.4/python-sdk/migration-guide.html | CORROBORATED (search excerpts); behaviour VERIFIED in real SDK |
| SDK API / spec for AI | https://sdk.genlayer.com/main/_static/ai/api.txt , `/spec.txt` | CORROBORATED; API names VERIFIED in the installed SDK |
| `genlayer.vm` module | https://sdk.genlayer.com/main/_modules/genlayer/vm.html | partly read; VERIFIED in the installed SDK source |
| Equivalence principle / non-determinism | https://docs.genlayer.com/developers/intelligent-contracts/equivalence-principle , `/features/non-determinism` | CORROBORATED; semantic of `run_nondet_default` VERIFIED on the real executor |
| Prompt-injection guidance | https://docs.genlayer.com/developers/intelligent-contracts/security-and-best-practices/prompt-injection | NOT read; design is independent and tested (see THREAT_MODEL) |
| Testing | https://docs.genlayer.com/developers/intelligent-contracts/testing | CORROBORATED; Direct Mode API VERIFIED in installed `genlayer-test` |
| Tooling | https://docs.genlayer.com/developers/intelligent-contracts/tooling-setup | CORROBORATED; linter VERIFIED by running it |
| Studio / networks / fees | https://docs.genlayer.com/developers/networks , `/decentralized-applications/fees-and-transaction-kit` , https://studio.genlayer.com | NOT VERIFIED (no Studio run, no fee measurement) |
| Repositories | https://github.com/genlayerlabs/genvm , https://github.com/genlayerlabs/skills | executor and runner binaries VERIFIED by running them |

## Facts verified against real artifacts

| Fact | How verified | Result |
|---|---|---|
| Header: first two lines `# v0.4.0` and `# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }`, then a blank line; later comments are safe | linter, `test_source_guards.py`, real executor loads the contract; mutant "comment glued under header" is killed | VERIFIED |
| `import genlayer as gl`, `gl.contract.Contract`, `@gl.storage.allow` above `@dataclass`, `gl.storage.TreeMap`, `gl.message.sender_address`, `gl.public.write/view` | installed SDK source, linter, deploy and `#get-schema` on the real executor | VERIFIED |
| Sized ints are annotations only | SDK source | VERIFIED (contract uses `str` fields only) |
| `gl.vm.run_nondet_default(leader_fn, validator_fn)` is the sandboxed API; `gl.vm.run_nondet` is unsandboxed; `run_nondet_unsafe` does not exist in v0.4 | SDK source; test bans `run_nondet(`; mutant using it is killed | VERIFIED |
| Leader raising an error makes the validator's input a non-`Return`; a validator that returns `False` is a disagreement | real executor scenarios (`disagreed` reported by the host) and Direct Mode | VERIFIED |
| `gl.nondet.exec_prompt` text mode returns the model's text | real LLM module with a fake provider | VERIFIED (fake provider only) |
| `hashlib.sha256` inside the real WASM runtime equals desktop `hashlib` for Unicode text | probe (`tools/probes`) and real-engine scenario | VERIFIED |
| Direct Mode: `direct_vm.run_validator`, `mock_llm`, `prank`, `expect_revert`; genlayer-test 0.30.0 mishandles JSON-valued mocks | ran the suite; `faithful_llm_mock` fixture in `conftest.py` | VERIFIED |
| Direct Mode does not exercise the sandbox, real consensus, leader rotation or real LLMs | by construction of the tool; compensated by real-engine scenarios | VERIFIED as a limitation |
| Total provider outage aborts the transaction (`INTERNAL_ERROR`) rather than raising to the contract | real engine (harness README, earlier probe) | VERIFIED |

## Versions in use

genlayer-test 0.30.0, genlayer-py 0.19.0, genvm-linter 0.11.1rc2 (run with `GENVM_VERSION=v0.6.0-rc14` to avoid a GitHub API
403), real engine executor/manager `v0.6.0-rc14` running the v0.4 runner, Python 3.13.18, pytest 9.2.0.
Studio v0.123 (announced 2026-11-23) is the target the user named; **it was not contacted**.

## Contradictions found between sources, and the resolution

| Source said | Reality | Resolution |
|---|---|---|
| Master prompt 6.1: `run_nondet_unsafe` | Does not exist in v0.4 | Use `run_nondet_default` (sandboxed validator) |
| Starter-kit examples with JSON-mode mocks | genlayer-test 0.30.0 breaks JSON-valued mocks | Text-mode LLM reply + fixed mock fixture |
| Public docs mention newer consensus naming (v0.6) | Contract targets the v0.4 runner | Pin the v0.4 runner; linter run against rc14 |
