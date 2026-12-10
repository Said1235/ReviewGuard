# CLAUDE.md — ReviewGuard

One GenLayer Intelligent Contract: `contracts/ReviewGuard.py` (GenVM v0.4). Not a DApp: no frontend, no backend, no second contract.

## Hard rules
* Header: first two lines are `# v0.4.0` and the `# { "Depends": "py-genlayer:kzybg95x…" }` line, then a **blank line**.
  Put comments only after the blank line (leading `#` lines are concatenated into the runner JSON).
* Use `gl.vm.run_nondet_default` only. `gl.vm.run_nondet` is unsandboxed; `run_nondet_unsafe` does not exist in v0.4.
* The validator must verify the COMPLETE canonical result (`_canonicalize`) and compare it exactly with an independent rerun. Never compare only a status. No scores, no tolerance.
* Fail closed: leader failure raises `[LLM_ERROR]`; validator returns `False` when it cannot verify; nothing is stored before consensus.
* Classification is derived by the contract (`_derive_classification`), never accepted from a model. Offsets are derived by the contract, never accepted from a model.
* Never claim a review is fake/authentic, a purchase happened, or accounts are related. Keep `NOTICE` on every response.
* Do not deploy, do not ask for or handle private keys or seed phrases, do not claim verification that did not run.
* Label results VERIFIED / NOT VERIFIED / FAILED. If a critical invariant cannot be verified, say NOT READY.

## Commands
```bash
S=<scratch>/venv; . $S/bin/activate; export GENVM_VERSION=v0.6.0-rc14      # avoids a GitHub API 403 in the linter
python -m pytest tests/direct -q -p no:cacheprovider                      # Direct Mode suite
genvm-lint check contracts/ReviewGuard.py                                 # E010 and E014 are known false positives here
python tools/mutation_runner.py contracts/ReviewGuard.py tools/mutants_reviewguard.py
source .real-engine/env.sh && python tools/real_engine/services.py up --llm
python tools/real_engine/reviewguard_check.py                             # real executor, fake provider
python tools/real_engine/services.py down
```
Background services and processes are stopped by long pauses; restart them before a real-engine run.

## Files
`SPEC.md` behaviour · `ARCHITECTURE.md` design · `SECURITY_INVARIANTS.md` I-01..I-20 · `THREAT_MODEL.md` threats and residual risks ·
`TEST_PLAN.md` · `OFFICIAL_SOURCES.md` · `VERIFICATION_REPORT.md` (exact results, limitations).

## When changing the contract
1. Change code. 2. Add or adjust a test that fails without the change. 3. Re-run the Direct suite, the real-engine script, and the mutation runner.
4. Update SECURITY_INVARIANTS.md only with tests that actually ran. 5. Update the SHA-256 in VERIFICATION_REPORT.md.
