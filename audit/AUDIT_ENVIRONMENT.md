# AUDIT_ENVIRONMENT

## Mode
Read-only on production code. Audit-only additions: `tests/audit/*` and `tools/real_engine/audit_real_check.py` (it works on temporary mutated *copies*
of the contract). Contract SHA-256 before and after: `007862c043a24a018a064897dfa3f50c653fbdb14bdf8be5e2a04bbd0eecd59a` (identical).

## Versions (EXECUTED: read from the environment)
| Item | Version |
|---|---|
| Python | 3.13.18 |
| pytest | 9.2.0 |
| genlayer-test (gltest) | 0.30.0 |
| genlayer-py | 0.19.0 |
| genvm-linter | 0.11.1rc2 (run with `GENVM_VERSION=v0.6.0-rc14` to avoid a GitHub API 403) |
| Real GenVM engine used in local harness | v0.6.0-rc14 (fake LLM provider) |
| pip-audit | 2.10.1 |
| Contract header | `# v0.4.0`, runner `py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0` |
| Studio | **not contacted** (target documented as v0.123) |

## Not available / not done
* No Studio, no testnet, no network consensus, no real LLM. Network access from the shell was off; packages were not installed beyond what existed
  (pip-audit had been installed earlier in the session).
* No deployment exists (see AUDIT_SOURCE_DEPLOYMENT_MATCH.md).

## Official documentation checked (WebFetch; content read, not remembered)
error-handling; consensus-v06-migration; equivalence-principle; testing (strict mocks). The v0.4 migration-guide fetch **failed** (not read).

## Documentation vs installed SDK (finding F-05)
| Topic | Public docs page | Installed SDK source |
|---|---|---|
| `run_nondet` | sandboxed | **unsandboxed**; validator error becomes Disagree |
| `run_nondet_unsafe` | unsandboxed | **does not exist** (0 references) |
| `run_nondet_default` | not mentioned | documented as recommended; validator sandboxed |

Decision: the contract uses `run_nondet_default` (line 439), the safe choice under the installed SDK, and does not use `run_nondet`.
Whether the SDK I read equals the build pinned in the header is NOT VERIFIED.

## Direct Mode caveats (relevant to every Direct result)
* The leader run is committed before `run_validator`, so rollback-on-disagreement is network behaviour and NOT verified.
* UNDETERMINED consensus, leader rotation, appeals and real LLM variance cannot be simulated.
* `direct_vm._captured_validators[-1]` holds the validator of the last evaluated record only (this caused a vacuous test that was found and fixed).
* `--leader-only` was never used as evidence.

## Real-engine harness
`tools/real_engine/services.py` (executor, manager, fake LLM provider controlled by `llm_mode.txt`). It is real GenVM bytecode execution with scripted
model output; it is NOT Studio and NOT multi-validator consensus. Its harness discards state for non-RETURN results (`gvm_harness.py`).

## Commands (reproduce)
```
cd /home/claude/reviewguard; . $S/venv/bin/activate; export GENVM_VERSION=v0.6.0-rc14
python -m pytest tests/audit -q -p no:cacheprovider        # 95 passed
python -m pytest tests/direct -q -p no:cacheprovider       # 365 passed
python -m pytest tests/audit tests/direct -q -p no:cacheprovider   # 460 passed
sha256sum contracts/ReviewGuard.py
```
