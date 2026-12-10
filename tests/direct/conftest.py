import sys

import pytest

from tests.direct.helpers import PROMPT_RE, SUBJECT, to_hex  # noqa: F401  (re-exported for convenience)


@pytest.fixture(autouse=True)
def faithful_llm_mock(monkeypatch):
    """WORKAROUND for genlayer-test 0.30.0 + GenVM v0.4: the stock mock auto-parses JSON-looking strings into
    dicts, but the v0.4 SDK requires the node's answer to be TEXT, so every JSON-valued mock fails with
    'text result is not a string'. Deliver the mocked string unparsed, like the real node does."""
    import gltest.direct.wasi_mock as wm

    original = wm._handle_llm_request

    def faithful(vm, data):
        response = vm._match_llm_mock(data.get("prompt", ""))
        if response is not None:
            return {"ok": response}
        return original(vm, data)

    monkeypatch.setattr(wm, "_handle_llm_request", faithful)


@pytest.fixture
def rg(direct_vm, direct_deploy):
    contract = direct_deploy("contracts/ReviewGuard.py")      # zero-argument deployment
    direct_vm.check_pickling = True                           # leader_fn / validator_fn must be cloudpickle-able
    return contract


@pytest.fixture
def mod(rg):
    """The loaded contract module, to unit-test the pure helpers (_canonicalize, _parse_llm_reply, ...)."""
    return sys.modules["_contract_ReviewGuard"]


@pytest.fixture
def prompts(monkeypatch):
    """Records every prompt sent to the LLM (leader AND validator) and counts the calls."""
    import genlayer.nondet as nd

    seen = []
    orig = nd.exec_prompt

    def spy(prompt, **kw):
        seen.append(prompt)
        return orig(prompt, **kw)

    monkeypatch.setattr(nd, "exec_prompt", spy)
    return seen


@pytest.fixture
def submit(direct_vm, rg):
    """submit(sender, nonce, text, subject=SUBJECT) -> (owner_hex, nonce)."""

    def _submit(sender, nonce, text, subject=SUBJECT):
        with direct_vm.prank(sender):
            rg.submit_review(subject, nonce, text)
        return to_hex(sender), nonce

    return _submit


@pytest.fixture
def evaluate(direct_vm, rg):
    def _evaluate(sender, owner_hex, nonce):
        with direct_vm.prank(sender):
            rg.evaluate_review(owner_hex, nonce)

    return _evaluate
