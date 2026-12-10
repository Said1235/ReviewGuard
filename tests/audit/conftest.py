"""AUDIT-ONLY fixtures. Nothing here changes contracts/ReviewGuard.py. Reuses the Direct Mode fixtures, forces
strict mock checking (an unused mock raises, see pytest.ini) and records, per scenario, exactly what the validator
received, what it independently produced, what it compared and what it returned."""
import copy
import json
import pathlib

import pytest

from tests.direct.conftest import *  # noqa: F401,F403  (rg, mod, submit, evaluate, prompts, faithful_llm_mock)
from tests.direct.helpers import PROMPT_RE

LOG = []
_UNSET = object()


@pytest.fixture(autouse=True)
def _strict_mocks(request):
    if "direct_vm" in request.fixturenames:
        request.getfixturevalue("direct_vm").strict_mocks = True
    yield


@pytest.fixture
def log():
    return LOG.append


@pytest.fixture
def run(direct_vm, rg, mod, submit, evaluate, direct_alice, log, monkeypatch):
    """run(case, text, leader_reply, validator_reply=None, leader_result=_UNSET, expect=False) -> entry.
    1) leader executes for real on the contract (mocked LLM = leader_reply) and the record is committed (Direct Mode)
    2) the validator function captured from that execution is run with a (possibly different) leader result and a
       (possibly different) mocked validator LLM reply."""
    n = {"i": 0}

    def _run(case, text, leader_reply, validator_reply=None, leader_result=_UNSET, expect=False, note=""):
        n["i"] += 1
        owner, nonce = submit(direct_alice, f"c{n['i']}", text)
        direct_vm.mock_llm(PROMPT_RE, leader_reply)
        evaluate(direct_alice, owner, nonce)
        committed = rg.get_review(owner, nonce)
        stored_result = copy.deepcopy(direct_vm._captured_validators[-1][0])
        direct_vm.clear_mocks()
        seen = {"canonicalize_input": [], "independent_result": []}
        orig_c, orig_r = mod._canonicalize, mod._run_assessment

        def c(res, t, d):
            seen["canonicalize_input"].append(copy.deepcopy(res))
            return orig_c(res, t, d)

        def r(p, t, d):
            try:
                out = orig_r(p, t, d)
                seen["independent_result"].append(copy.deepcopy(out))
                return out
            except Exception as e:                       # noqa: BLE001
                seen["independent_result"].append("RAISED " + repr(e)[:80])
                raise

        monkeypatch.setattr(mod, "_canonicalize", c)
        monkeypatch.setattr(mod, "_run_assessment", r)
        if validator_reply is not None:
            direct_vm.mock_llm(PROMPT_RE, validator_reply)
        kw = {} if leader_result is _UNSET else {"leader_result": leader_result}
        got = direct_vm.run_validator(**kw)
        monkeypatch.setattr(mod, "_canonicalize", orig_c)
        monkeypatch.setattr(mod, "_run_assessment", orig_r)
        proposal_seen = seen["canonicalize_input"][0] if seen["canonicalize_input"] else None
        indep = seen["independent_result"][0] if seen["independent_result"] else None
        entry = {
            "case": case, "source_text": text, "leader_llm_reply": leader_reply, "validator_llm_reply": validator_reply,
            "leader_proposal_received_by_validator": proposal_seen,
            "validator_independent_result": indep,
            "validator_ran_llm": bool(seen["independent_result"]),
            "canonical_comparison_equal": (None if not isinstance(indep, dict) or proposal_seen is None else
                                           json.dumps(proposal_seen, sort_keys=True) == json.dumps(indep, sort_keys=True)),
            "validator_return": got, "expected": expect,
            "state_written_by_leader_run_in_direct_mode": committed["state"], "stored_classification": committed["classification"],
            "stored_result_hash": committed["result_hash"][:16], "note": note,
            "direct_mode_caveat": "Direct Mode commits the leader run before the validator runs; real rollback on disagreement "
                                  "is network behaviour and is NOT verified here.",
        }
        log(entry)
        assert got is expect, entry
        return entry, stored_result

    return _run


def pytest_sessionfinish(session, exitstatus):
    if LOG:
        p = pathlib.Path("audit/results")
        p.mkdir(parents=True, exist_ok=True)
        (p / "scenario_log.json").write_text(json.dumps(LOG, indent=1, default=str))
