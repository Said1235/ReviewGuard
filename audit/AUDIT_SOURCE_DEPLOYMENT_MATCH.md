# AUDIT_SOURCE_DEPLOYMENT_MATCH

**Status: NOT VERIFIABLE (INV-20).** No deployment of ReviewGuard exists, none was made, and none was authorized. The repository contains only
`.env.example` (no deployed address, no network, no transaction hash).

## What can be stated
* Reviewed source: `contracts/ReviewGuard.py`, 516 lines, SHA-256 `007862c043a24a018a064897dfa3f50c653fbdb14bdf8be5e2a04bbd0eecd59a`.
  Recorded at audit start (`audit_hash_start.txt`, scratch), re-checked after the real-engine experiments and at the end: identical.
* Header: `# v0.4.0` and `# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }` followed by a blank line.
* The installed SDK read during the audit is NOT shown to be the build behind that runner hash (F-05).

## Checklist for whoever deploys (none of this was run)
1. Compute `sha256sum contracts/ReviewGuard.py` and compare with the value above. Any difference means the audit does not apply.
2. Deploy the *file bytes* unchanged to a **test** network only (Studio / testnet). No public production deployment is recommended before Studio tests pass.
3. Record the deployment transaction hash, contract address, network, Studio/node version, and the header's runner hash.
4. Read the deployed code back from the network (if the explorer/RPC offers it) and compare its SHA-256 with step 1.
5. Call `get_policy()` and compare `policy_version == "RG-POLICY-1"`, the limits, and the notice text with the source.
6. Keep the audit tests (`tests/audit`, `tests/direct`) and the Studio template (`tests/integration/test_reviewguard_studio.py`, NOT EXECUTED so far) tied to that hash.
7. No private keys or seed phrases belong in this repository or in any prompt; use a test wallet.

Until steps 1-5 are done, "the deployed contract is the audited contract" must not be claimed.
