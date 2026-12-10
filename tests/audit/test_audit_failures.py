"""Section 9: failure injection. Each case records the exact outcome and the resulting contract state.
   Direct Mode limits (stated, not hidden): consensus UNDETERMINED / leader rotation / real rollback are network behaviour
   and cannot be produced here."""
import copy

import pytest

from tests.audit.conftest import _UNSET
from tests.direct.helpers import CLEAN, MULTI, PROMPT_RE, proposal, reply, to_hex

PROMO = ("PROMOTIONAL_CONTENT", "Visit https://shop.example/deal for 50% off")


def state_of(rg, owner, nonce):
    r = rg.get_review(owner, nonce)
    return r["state"], r["classification"], r["result_hash"], r["findings"]


def committed(direct_vm, submit, evaluate, alice, nonce="n1", text=MULTI, llm=None):
    owner, nonce = submit(alice, nonce, text)
    direct_vm.mock_llm(PROMPT_RE, llm or reply("ASSESSABLE", [PROMO]))
    evaluate(alice, owner, nonce)
    direct_vm.clear_mocks()
    return owner, nonce, direct_vm._captured_validators[-1][2]


# ---- cases 1-7: leader/validator error combinations at the validator function ------------------------------------
def test_1_leader_ok_validator_provider_outage_is_disagreement(direct_vm, rg, mod, submit, evaluate, direct_alice, monkeypatch, log):
    owner, nonce, vfn = committed(direct_vm, submit, evaluate, direct_alice)
    nd = mod.gl.nondet

    def boom(prompt, **kw):
        raise nd.NondetException(causes=["timeout"], ctx={})

    monkeypatch.setattr(nd, "exec_prompt", boom)
    got = direct_vm.run_validator()
    log({"case": "9.1 leader ok, validator LLM outage", "validator_return": got, "expected": False})
    assert got is False


@pytest.mark.parametrize("err", [Exception("[LLM_ERROR] NOT_JSON"), Exception("[EXPECTED] NOT_OWNER"), Exception("boom")])
def test_2_3_4_5_leader_userror_never_agreed_even_if_validator_would_succeed(direct_vm, submit, evaluate, direct_alice, err, log):
    """2: leader fails / validator would succeed. 4: matching deterministic errors. 5: leader UserError.
    NOTE: the official error-handling example agrees when both hit the SAME business error; this contract deliberately
    disagrees (fail closed, rotates leader). Safe, but a liveness cost (see AUDIT_FINDINGS F-04)."""
    owner, nonce, vfn = committed(direct_vm, submit, evaluate, direct_alice)
    got = direct_vm.run_validator(leader_error=err)           # no validator LLM mock registered: it must not even try
    log({"case": f"9.2/9.4/9.5 leader UserError({err})", "validator_return": got, "expected": False})
    assert got is False


def test_6_leader_vmerror_and_7_unexpected_result_types(direct_vm, submit, evaluate, direct_alice, log):
    import genlayer.vm as gl_vm

    owner, nonce, vfn = committed(direct_vm, submit, evaluate, direct_alice)
    for label, value in [("VMError", gl_vm.VMError("exit_code 1 # oom")), ("None", None), ("str", "not a Result"),
                         ("dict (not Return)", {"assessment_state": "ASSESSABLE"}), ("bytes", b"x"), ("int", 7)]:
        got = vfn(value)
        log({"case": f"9.6/9.7 validator_fn({label})", "validator_return": got, "expected": False})
        assert got is False, label


def test_validator_exception_is_never_returned_as_agreement(direct_vm, mod, submit, evaluate, direct_alice, monkeypatch, log):
    owner, nonce, vfn = committed(direct_vm, submit, evaluate, direct_alice)
    monkeypatch.setattr(mod, "_run_assessment", lambda *a: (_ for _ in ()).throw(ValueError("unhandled")))
    try:
        got = direct_vm.run_validator()
        outcome = f"returned {got!r}"
        assert got is not True
    except ValueError:
        outcome = "ValueError propagated (the executor maps an unhandled validator error to Disagree; see real-engine audit)"
    log({"case": "9.x validator raises an unhandled exception", "outcome": outcome})


# ---- cases 8-10: model output problems at the leader --------------------------------------------------------------
@pytest.mark.parametrize("name,llm", [
    ("empty output", ""),
    ("truncated JSON", '{"assessment_state": "ASSESSABLE", "findings": [{"reason_code": "PROMOTIONAL_CON'),
    ("valid JSON, invalid semantics (fabricated quote)", reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", "this quote is not in the review")])),
    ("valid JSON, unknown reason code", reply("ASSESSABLE", [("APPROVED", MULTI[:20])])),
    ("valid JSON, INSUFFICIENT with findings", reply("INSUFFICIENT", [PROMO])),
    ("valid JSON, wrong types", '{"assessment_state": 1, "findings": {}}'),
])
def test_8_9_10_bad_model_output_never_becomes_a_result(direct_vm, rg, submit, evaluate, direct_alice, name, llm, log):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, llm)
    before = state_of(rg, owner, nonce)
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("LLM_ERROR"):
        rg.evaluate_review(owner, nonce)
    after = state_of(rg, owner, nonce)
    log({"case": f"9.8-10 leader {name}", "state_before": before[:3], "state_after": after[:3]})
    assert after == before and after[0] == "SUBMITTED" and after[1] == "" and after[2] == ""


def test_9_x_provider_outage_at_leader_is_llm_error_not_a_verdict(direct_vm, rg, mod, submit, direct_alice, monkeypatch, log):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    nd = mod.gl.nondet
    monkeypatch.setattr(nd, "exec_prompt", lambda p, **k: (_ for _ in ()).throw(nd.NondetException(causes=["timeout"], ctx={})))
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("LLM_UNAVAILABLE"):
        rg.evaluate_review(owner, nonce)
    assert state_of(rg, owner, nonce)[0] == "SUBMITTED"


# ---- case 11: storage write fails after successful consensus -------------------------------------------------------
def test_11_failure_between_consensus_and_storage_never_exposes_an_evaluated_state(direct_vm, rg, mod, submit, direct_alice, monkeypatch, log):
    """The contract writes assessment_state/classification/findings BEFORE computing result_hash and setting state.
    If _result_hash raised, Direct Mode shows what survives; real GenVM discards state of a reverted transaction
    (platform behaviour: NOT independently verified in this audit). Either way get_review must not serve EVALUATED."""
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    orig_hash = mod._result_hash
    monkeypatch.setattr(mod, "_result_hash", lambda canon: (_ for _ in ()).throw(RuntimeError("simulated storage/serialisation failure")))
    with direct_vm.prank(direct_alice), pytest.raises(Exception, match="simulated"):
        rg.evaluate_review(owner, nonce)
    raw = rg._instance.reviews[owner + ":" + nonce]
    partial = {"state": raw.state, "assessment_state": raw.assessment_state, "classification": raw.classification, "result_hash": raw.result_hash}
    log({"case": "9.11 failure after consensus, before the final write", "observed_partial_state_in_direct_mode": partial})
    assert raw.state == "SUBMITTED" and raw.result_hash == ""
    monkeypatch.setattr(mod, "_result_hash", orig_hash)      # restore ONLY this patch (undo() would also drop the LLM-mock fixture)
    view = rg.get_review(owner, nonce)
    assert view["state"] == "SUBMITTED"                       # never presented as an evaluated report
    # retry still possible
    direct_vm.clear_mocks(); direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    with direct_vm.prank(direct_alice):
        rg.evaluate_review(owner, nonce)
    assert rg.get_review(owner, nonce)["state"] == "EVALUATED"


# ---- additional leader proposals that must be refused (kill remaining mutants in the audit suite) --------------------
def test_leader_proposals_the_validator_must_refuse_before_any_llm_work(direct_vm, rg, submit, evaluate, direct_alice, log, prompts):
    """Every case below is built for the SAME text/digest as the validator under test, so the ONLY thing wrong with each
    proposal is the defect named in its label (a wrong digest would reject everything and make the test vacuous)."""
    owner, nonce, vfn = committed(direct_vm, submit, evaluate, direct_alice)
    base = proposal(MULTI, [PROMO])
    f0 = base["findings"][0]
    spam = proposal(MULTI, [("SPAM_LIKE_CONTENT", "Buy now buy now buy now")])["findings"][0]
    cases = {
        "CONTROL (valid proposal, must NOT be refused)": base,
        "bool start_offset (False == 0)": dict(base, findings=[dict(spam, start_offset=False)]),
        "bool end_offset (True != 23 but type bool)": dict(base, findings=[dict(spam, end_offset=True)]),
        "INSUFFICIENT with findings": dict(base, assessment_state="INSUFFICIENT"),
        "offsets shifted by one": dict(base, findings=[dict(f0, start_offset=f0["start_offset"] + 1, end_offset=f0["end_offset"] + 1)]),
        "end_offset beyond the text": dict(base, findings=[dict(f0, end_offset=len(MULTI) + 5)]),
        "quote changed, offsets kept": dict(base, findings=[dict(f0, quote=f0["quote"][:-1] + "X")]),
        "unknown reason code": dict(base, findings=[dict(f0, reason_code="APPROVED")]),
    }
    for name, lr in cases.items():
        direct_vm.clear_mocks()
        calls_before = len(prompts)
        if name.startswith("CONTROL"):
            direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
            got = direct_vm.run_validator(leader_result=lr)
            assert got is True and len(prompts) == calls_before + 1               # control: agrees AND used the LLM
            log({"case": "validator control (valid proposal)", "validator_return": got, "expected": True})
            continue
        got = direct_vm.run_validator(leader_result=lr)
        log({"case": "validator refuses: " + name, "validator_return": got, "expected": False, "llm_calls_by_validator": len(prompts) - calls_before})
        assert got is False, name
        assert len(prompts) == calls_before, f"{name}: rejected only AFTER spending an LLM call (or by accident)"
    # non-first-occurrence offsets need a text where the quote occurs twice (separate record + its own validator)
    twice = "Please use code SAVE20 now. Really, use code SAVE20 again."
    q = "use code SAVE20"
    assert twice.count(q) == 2
    second = twice.rfind(q)
    tp = proposal(twice, [("PROMOTIONAL_CONTENT", q)])
    tp["findings"][0]["start_offset"] = second
    tp["findings"][0]["end_offset"] = second + len(q)
    owner2, nonce2 = submit(direct_alice, "n2", twice)
    direct_vm.clear_mocks()
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", q)]))
    evaluate(direct_alice, owner2, nonce2)
    direct_vm.clear_mocks()
    calls_before = len(prompts)
    got = direct_vm.run_validator(leader_result=tp)
    log({"case": "validator refuses: non-first-occurrence offsets", "validator_return": got, "expected": False})
    assert got is False and len(prompts) == calls_before
