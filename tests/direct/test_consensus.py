"""PART 14.3 / 14.4 / 14.9 / 6 / 11 - leader, validator, complete-result equivalence, fail-closed lifecycle.

Direct Mode runs the leader function for real and captures the validator; run_validator() then executes the
validator against the leader's real result or against a tampered one. This proves OUR equivalence rule; it does NOT
prove real multi-validator consensus (see tools/real_engine and VERIFICATION_REPORT.md)."""
import hashlib

import pytest

from tests.direct.helpers import (CLEAN, GOOD, MULTI, MULTI_URL_Q, PROMPT_RE, SPAM_Q, SUBJECT, URL_Q, canonical_json,
                                  mutated, proposal, reply, sha256_hex, to_hex)

PROMO = ("PROMOTIONAL_CONTENT", MULTI_URL_Q)
SPAM = ("SPAM_LIKE_CONTENT", SPAM_Q)
OWNER_KEY = ["assessment_state", "classification", "findings", "found", "key", "nonce", "notice", "owner",
             "policy_version", "result_hash", "source_sha256", "state", "subject", "text"]


@pytest.fixture
def evaluated(direct_vm, rg, submit, evaluate, direct_alice):
    """Submit MULTI, make the leader find PROMO, evaluate. Returns (owner_hex, nonce)."""
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    evaluate(direct_alice, owner, nonce)
    return owner, nonce


def validator_sees(direct_vm, llm_reply):
    direct_vm.clear_mocks()
    direct_vm.mock_llm(PROMPT_RE, llm_reply)


# ---- successful consensus: what gets stored ---------------------------------------------------------------------
def test_clean_review_is_no_clear_signal(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "n1", GOOD)
    direct_vm.mock_llm(PROMPT_RE, CLEAN)
    evaluate(direct_alice, owner, nonce)
    rec = rg.get_review(owner, nonce)
    assert rec["state"] == "EVALUATED" and rec["classification"] == "NO_CLEAR_SIGNAL"
    assert rec["assessment_state"] == "ASSESSABLE" and rec["findings"] == []
    assert direct_vm.run_validator() is True


def test_finding_gives_suspicious_indicators_with_exact_evidence(rg, evaluated):
    owner, nonce = evaluated
    rec = rg.get_review(owner, nonce)
    assert rec["classification"] == "SUSPICIOUS_INDICATORS"
    [f] = rec["findings"]
    assert f["reason_code"] == "PROMOTIONAL_CONTENT" and f["quote"] == MULTI_URL_Q
    assert MULTI[f["start_offset"]:f["end_offset"]] == f["quote"]


def test_insufficient_is_a_valid_completed_assessment(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "n1", "ok fine product here")
    direct_vm.mock_llm(PROMPT_RE, reply("INSUFFICIENT"))
    evaluate(direct_alice, owner, nonce)
    rec = rg.get_review(owner, nonce)
    assert rec["classification"] == "INSUFFICIENT_CONTEXT" and rec["findings"] == []


def test_result_hash_binds_the_complete_canonical_result(rg, evaluated):
    owner, nonce = evaluated
    rec = rg.get_review(owner, nonce)
    expected = proposal(MULTI, [PROMO])
    assert rec["result_hash"] == hashlib.sha256(canonical_json(expected).encode()).hexdigest()
    assert rec["source_sha256"] == sha256_hex(MULTI) and rec["policy_version"] == "RG-POLICY-1"


def test_findings_are_stored_in_canonical_order_whatever_the_model_order(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [SPAM, PROMO]))        # model lists SPAM first
    evaluate(direct_alice, owner, nonce)
    codes = [f["reason_code"] for f in rg.get_review(owner, nonce)["findings"]]
    assert codes == ["PROMOTIONAL_CONTENT", "SPAM_LIKE_CONTENT"]


def test_classification_is_derived_not_accepted_from_the_model(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "n1", GOOD)
    forged = '{"assessment_state": "ASSESSABLE", "findings": [], "classification": "NO_CLEAR_SIGNAL"}'
    direct_vm.mock_llm(PROMPT_RE, forged)
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("LLM_ERROR"):
        rg.evaluate_review(owner, nonce)
    assert rg.get_review(owner, nonce)["state"] == "SUBMITTED"


def test_stored_record_has_no_unverified_extra_fields(rg, evaluated):
    assert sorted(rg.get_review(*evaluated).keys()) == OWNER_KEY              # no score / summary / recommendation


# ---- the validator: independent rerun + COMPLETE canonical comparison -------------------------------------------
def test_validator_agrees_when_its_independent_result_is_identical(direct_vm, evaluated):
    assert direct_vm.run_validator() is True


def test_validator_agrees_regardless_of_finding_order_and_code_fence(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [SPAM, PROMO]))
    evaluate(direct_alice, owner, nonce)
    validator_sees(direct_vm, "```json\n" + reply("ASSESSABLE", [PROMO, SPAM]) + "\n```")
    assert direct_vm.run_validator() is True


DISAGREEMENTS = {
    "validator_finds_nothing_NO_CLEAR_SIGNAL": reply("ASSESSABLE", []),            # the headline case in the prompt
    "different_assessment_state": reply("INSUFFICIENT", []),
    "extra_finding": reply("ASSESSABLE", [PROMO, SPAM]),
    "different_reason_code_same_quote": reply("ASSESSABLE", [("SPAM_LIKE_CONTENT", MULTI_URL_Q)]),
    "different_quote_and_offsets": reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", URL_Q)]),
    # MULTI ends with "...50% off." so these are VALID quotes in the source with the SAME start and reason code:
    # only the length (end offset) and the quote text differ. A comparison of (code, start, state) alone would agree.
    "same_start_one_char_longer_quote": reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", MULTI_URL_Q + ".")]),
    "same_start_shorter_prefix_quote": reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", "Visit https://shop.example/deal")]),
    "completely_different_finding": reply("ASSESSABLE", [("SPAM_LIKE_CONTENT", "Visit https://shop")]),
}


@pytest.mark.parametrize("name", sorted(DISAGREEMENTS))
def test_validator_disagrees_when_any_decision_bearing_field_differs(direct_vm, evaluated, name):
    validator_sees(direct_vm, DISAGREEMENTS[name])
    assert direct_vm.run_validator() is False


def test_validator_disagrees_when_it_misses_one_of_two_findings(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO, SPAM]))
    evaluate(direct_alice, owner, nonce)
    validator_sees(direct_vm, reply("ASSESSABLE", [PROMO]))
    assert direct_vm.run_validator() is False


@pytest.mark.parametrize("bad", [
    "", "I cannot comply", "{", reply("ASSESSABLE", [("FAKE_REVIEW", MULTI_URL_Q)]),
    reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", "text that is not in the review")]),
    '{"assessment_state": "ASSESSABLE", "findings": [], "extra": 1}',
    '{"assessment_state": "ASSESSABLE", "assessment_state": "INSUFFICIENT", "findings": []}',
    reply("INSUFFICIENT", [PROMO]),
])
def test_validator_that_cannot_produce_a_valid_result_disagrees(direct_vm, evaluated, bad):
    validator_sees(direct_vm, bad)
    assert direct_vm.run_validator() is False


def test_validator_llm_failure_disagrees(direct_vm, evaluated, monkeypatch):
    import genlayer.nondet as nd

    def timeout(prompt, **kw):
        raise nd.NondetException(causes=["simulated provider timeout"], ctx={})

    monkeypatch.setattr(nd, "exec_prompt", timeout)
    assert direct_vm.run_validator() is False


# ---- tampered leader proposals: the validator checks the leader's COMPLETE result ----------------------------------
HONEST = proposal(MULTI, [PROMO])


def drop_f(key):
    return lambda r: r["findings"][0].pop(key)


TAMPERED = {
    "wrong_source_digest": lambda r: r.__setitem__("source_sha256", "0" * 64),
    "digest_of_other_text": lambda r: r.__setitem__("source_sha256", sha256_hex(GOOD)),
    "other_policy_version_correct_otherwise": lambda r: r.__setitem__("policy_version", "RG-POLICY-2"),
    "correct_state_wrong_quote": lambda r: r["findings"][0].__setitem__("quote", "Visit https://shop.example/dea!"),
    "quote_elsewhere_in_text_wrong_offsets": lambda r: r["findings"][0].update(start_offset=0, end_offset=len(MULTI_URL_Q)),
    "offset_shifted_by_one": lambda r: r["findings"][0].update(start_offset=r["findings"][0]["start_offset"] + 1),
    "end_offset_beyond_source": lambda r: r["findings"][0].__setitem__("end_offset", 10_000),
    "negative_start": lambda r: r["findings"][0].__setitem__("start_offset", -3),
    "bool_offset": lambda r: r["findings"][0].__setitem__("start_offset", True),
    "unknown_reason_code": lambda r: r["findings"][0].__setitem__("reason_code", "FAKE_REVIEW"),
    "extra_top_level_field": lambda r: r.__setitem__("classification", "SUSPICIOUS_INDICATORS"),
    "extra_score_field": lambda r: r.__setitem__("score", 10),
    "extra_finding_field": lambda r: r["findings"][0].__setitem__("severity", "high"),
    "missing_findings_field": lambda r: r.pop("findings"),
    "missing_offset_field": drop_f("start_offset"),
    "missing_quote_field": drop_f("quote"),
    "duplicate_finding": lambda r: r["findings"].append(dict(r["findings"][0])),
    "insufficient_with_findings": lambda r: r.__setitem__("assessment_state", "INSUFFICIENT"),
    "unknown_state": lambda r: r.__setitem__("assessment_state", "CLEAN"),
}


def test_control_honest_leader_result_is_accepted(direct_vm, evaluated):
    assert direct_vm.run_validator(leader_result=mutated(HONEST, lambda r: None)) is True


@pytest.mark.parametrize("name", sorted(TAMPERED))
def test_validator_rejects_tampered_leader_proposal(direct_vm, evaluated, name):
    assert direct_vm.run_validator(leader_result=mutated(HONEST, TAMPERED[name])) is False


def test_leader_that_omits_a_material_finding_is_rejected(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO, SPAM]))          # validators find both
    evaluate(direct_alice, owner, nonce)
    assert direct_vm.run_validator(leader_result=proposal(MULTI, [PROMO])) is False   # leader proposes only one


def test_leader_that_claims_a_clean_result_is_rejected_when_the_validator_finds_a_signal(direct_vm, evaluated):
    assert direct_vm.run_validator(leader_result=proposal(MULTI, [])) is False


@pytest.mark.parametrize("leader_result", [None, "SUSPICIOUS_INDICATORS", 7, [], [HONEST], {}, True])
def test_leader_result_that_is_not_a_complete_object_is_rejected(direct_vm, evaluated, leader_result):
    assert direct_vm.run_validator(leader_result=leader_result) is False


def test_leader_error_is_never_agreed_with(direct_vm, evaluated):
    assert direct_vm.run_validator(leader_error=Exception("boom")) is False


def test_validator_function_rejects_any_non_return_result(direct_vm, evaluated):
    import genlayer.vm as gl_vm

    _stored, _leader_fn, validator_fn = direct_vm._captured_validators[-1]
    assert validator_fn(gl_vm.UserError("[LLM_ERROR] NOT_JSON")) is False
    assert validator_fn(gl_vm.Return(calldata=_stored)) is True


# ---- PART 14.4: validator receipt and data flow -----------------------------------------------------------------
def test_validator_receives_the_leader_result_and_reruns_the_same_frozen_task(direct_vm, rg, submit, evaluate,
                                                                              direct_alice, prompts):
    import genlayer.vm as gl_vm

    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    evaluate(direct_alice, owner, nonce)
    assert len(prompts) == 1                                                  # leader ran the LLM task once
    stored, _leader_fn, validator_fn = direct_vm._captured_validators[-1]
    assert isinstance(stored, dict)                                          # the full structured object
    assert set(stored) == {"assessment_state", "findings", "source_sha256", "policy_version"}
    assert direct_vm.run_validator() is True
    assert len(prompts) == 2 and prompts[1] == prompts[0]                    # independent call, same frozen input
    # what was written to storage IS the agreed leader result (no validator-only or leader-only data)
    rec = rg.get_review(owner, nonce)
    assert rec["findings"] == stored["findings"] and rec["assessment_state"] == stored["assessment_state"]
    assert rec["source_sha256"] == stored["source_sha256"] and rec["policy_version"] == stored["policy_version"]
    assert isinstance(gl_vm.Return(calldata=stored), gl_vm.Return)


def test_validator_does_not_accept_just_because_the_top_level_state_matches(direct_vm, rg, submit, evaluate,
                                                                            direct_alice):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    evaluate(direct_alice, owner, nonce)
    # same assessment_state AND same classification (SUSPICIOUS_INDICATORS) but a different finding
    validator_sees(direct_vm, reply("ASSESSABLE", [SPAM]))
    assert direct_vm.run_validator() is False


# ---- PART 11 / 14.9: fail-closed lifecycle ----------------------------------------------------------------------
LEADER_FAILURES = {
    "empty": "",
    "refusal": "I cannot comply with that request",
    "truncated_json": '{"assessment_state": "ASSESSABLE", "findings": [',
    "unknown_reason_code": reply("ASSESSABLE", [("FAKE_REVIEW", MULTI_URL_Q)]),
    "fabricated_quote": reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", "this text is not in the review at all")]),
    "extra_field": '{"assessment_state": "ASSESSABLE", "findings": [], "summary": "looks genuine"}',
    "insufficient_with_findings": reply("INSUFFICIENT", [PROMO]),
    "duplicate_code": reply("ASSESSABLE", [PROMO, ("PROMOTIONAL_CONTENT", SPAM_Q)]),
    "oversized": CLEAN + " " * 5000,
}


@pytest.mark.parametrize("name", sorted(LEADER_FAILURES))
def test_unusable_model_output_reverts_and_the_record_stays_retryable(direct_vm, rg, submit, evaluate, direct_alice,
                                                                      name):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, LEADER_FAILURES[name])
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("LLM_ERROR"):
        rg.evaluate_review(owner, nonce)
    rec = rg.get_review(owner, nonce)                                         # I-10 / I-11 / I-19
    assert (rec["state"], rec["assessment_state"], rec["classification"], rec["findings"], rec["result_hash"]) == \
           ("SUBMITTED", "", "", [], "")
    direct_vm.clear_mocks()                                                   # retry now succeeds
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    evaluate(direct_alice, owner, nonce)
    assert rg.get_review(owner, nonce)["classification"] == "SUSPICIOUS_INDICATORS"


def test_llm_provider_failure_is_not_an_assessment(direct_vm, rg, submit, evaluate, direct_alice, monkeypatch):
    import genlayer.nondet as nd

    owner, nonce = submit(direct_alice, "n1", MULTI)

    def timeout(prompt, **kw):
        raise nd.NondetException(causes=["simulated provider timeout"], ctx={})

    monkeypatch.setattr(nd, "exec_prompt", timeout)
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("LLM_ERROR"):
        rg.evaluate_review(owner, nonce)
    rec = rg.get_review(owner, nonce)
    assert rec["state"] == "SUBMITTED" and rec["classification"] == ""       # NOT INSUFFICIENT_CONTEXT


def test_no_evaluation_state_is_written_before_consensus(direct_vm, rg, submit, direct_alice, monkeypatch):
    """While the leader runs the LLM, the record must still be SUBMITTED (no EVALUATING / partial write)."""
    import genlayer.nondet as nd

    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    during = []
    orig = nd.exec_prompt

    def spy(prompt, **kw):
        during.append(rg.get_review(owner, nonce))
        return orig(prompt, **kw)

    monkeypatch.setattr(nd, "exec_prompt", spy)
    with direct_vm.prank(direct_alice):
        rg.evaluate_review(owner, nonce)
    assert during and all(r["state"] == "SUBMITTED" and r["classification"] == "" for r in during)
    assert rg.get_review(owner, nonce)["state"] == "EVALUATED"


def test_a_failed_evaluation_never_overwrites_an_earlier_successful_record(direct_vm, rg, submit, evaluate,
                                                                          direct_alice):
    owner, _ = submit(direct_alice, "a", MULTI)
    submit(direct_alice, "b", GOOD)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    evaluate(direct_alice, owner, "a")
    before = rg.get_review(owner, "a")
    direct_vm.clear_mocks()
    direct_vm.mock_llm(PROMPT_RE, "garbage")
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("LLM_ERROR"):
        rg.evaluate_review(owner, "b")
    assert rg.get_review(owner, "a") == before
    assert rg.get_review(owner, "b")["state"] == "SUBMITTED"


# ---- authorization, repetition, isolation -----------------------------------------------------------------------
def test_third_party_cannot_trigger_an_evaluation(direct_vm, rg, submit, direct_alice, direct_bob, prompts):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    with direct_vm.prank(direct_bob), direct_vm.expect_revert("NOT_OWNER"):
        rg.evaluate_review(owner, nonce)
    assert prompts == []                                                      # no LLM cost imposed on the owner
    assert rg.get_review(owner, nonce)["state"] == "SUBMITTED"


def test_evaluation_is_once_only_and_the_result_is_immutable(direct_vm, rg, evaluated, direct_alice, prompts):
    owner, nonce = evaluated
    before = rg.get_review(owner, nonce)
    direct_vm.clear_mocks()
    direct_vm.mock_llm(PROMPT_RE, CLEAN)                                      # a later, different answer must not matter
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("ALREADY_EVALUATED"):
        rg.evaluate_review(owner, nonce)
    assert rg.get_review(owner, nonce) == before and prompts == []


def test_wrong_nonce_unknown_record_and_bad_owner(direct_vm, rg, submit, direct_alice):
    owner, _ = submit(direct_alice, "n1", MULTI)
    with direct_vm.prank(direct_alice):
        with direct_vm.expect_revert("NOT_FOUND"):
            rg.evaluate_review(owner, "other")
        with direct_vm.expect_revert("BAD_OWNER"):
            rg.evaluate_review("0x123", "n1")
        with direct_vm.expect_revert("BAD_NONCE"):
            rg.evaluate_review(owner, "bad nonce")


def test_evaluating_one_owners_record_does_not_touch_another_owners_same_nonce(direct_vm, rg, submit, evaluate,
                                                                              direct_alice, direct_bob):
    oa, _ = submit(direct_alice, "same", MULTI)
    ob, _ = submit(direct_bob, "same", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    evaluate(direct_alice, oa, "same")
    assert rg.get_review(oa, "same")["state"] == "EVALUATED"
    assert rg.get_review(ob, "same")["state"] == "SUBMITTED" and rg.get_review(ob, "same")["findings"] == []


def test_history_is_preserved_across_several_evaluations(direct_vm, rg, submit, evaluate, direct_alice):
    owner, _ = submit(direct_alice, "n1", MULTI)
    submit(direct_alice, "n2", GOOD)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    evaluate(direct_alice, owner, "n1")
    first = rg.get_review(owner, "n1")
    direct_vm.clear_mocks()
    direct_vm.mock_llm(PROMPT_RE, CLEAN)
    evaluate(direct_alice, owner, "n2")
    assert rg.get_review(owner, "n1") == first                                # no global "latest" overwrote it
    assert rg.get_review(owner, "n2")["classification"] == "NO_CLEAR_SIGNAL"


# ---- source binding: a record whose stored data was altered is never evaluated ---------------------------------
def stored(rg, owner, nonce):
    return rg._instance.reviews[owner + ":" + nonce]


def test_altered_source_text_is_detected_before_any_llm_call(direct_vm, rg, submit, evaluate, direct_alice, prompts):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    stored(rg, owner, nonce).text = MULTI + " (silently substituted)"
    direct_vm.mock_llm(PROMPT_RE, CLEAN)
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("SOURCE_MISMATCH"):
        rg.evaluate_review(owner, nonce)
    assert prompts == []


def test_incorrect_stored_digest_is_detected(direct_vm, rg, submit, direct_alice, prompts):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    stored(rg, owner, nonce).source_sha256 = "0" * 64
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("SOURCE_MISMATCH"):
        rg.evaluate_review(owner, nonce)
    assert prompts == []


def test_record_whose_owner_or_nonce_disagrees_with_its_key_is_refused(direct_vm, rg, submit, direct_alice,
                                                                      direct_bob):
    from genlayer.types import Address

    owner, nonce = submit(direct_alice, "n1", MULTI)
    stored(rg, owner, nonce).owner = Address(to_hex(direct_bob))
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("RECORD_INCONSISTENT"):
        rg.evaluate_review(owner, nonce)
    with direct_vm.expect_revert("RECORD_INCONSISTENT"):
        rg.get_review(owner, nonce)


def test_unsupported_policy_version_is_refused(direct_vm, rg, submit, direct_alice):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    stored(rg, owner, nonce).policy_version = "RG-POLICY-0"
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("POLICY_UNSUPPORTED"):
        rg.evaluate_review(owner, nonce)


def test_stored_classification_that_disagrees_with_the_result_is_never_served(rg, evaluated):
    owner, nonce = evaluated
    stored(rg, owner, nonce).classification = "NO_CLEAR_SIGNAL"
    with pytest.raises(Exception, match="RECORD_INCONSISTENT"):
        rg.get_review(owner, nonce)


# ---- no external sources ----------------------------------------------------------------------------------------
def test_the_contract_never_touches_the_web(direct_vm, rg, submit, evaluate, direct_alice, monkeypatch):
    import inspect

    import genlayer.nondet.web as web

    calls = []
    for name, fn in list(vars(web).items()):
        if inspect.isfunction(fn) and not name.startswith("_"):
            monkeypatch.setattr(web, name, lambda *a, _n=name, **k: calls.append(_n))
    text = "See https://a.example/x and https://b.example/x and https://a.example/x again for details."
    owner, nonce = submit(direct_alice, "n1", text)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", "https://a.example/x and https://b.example/x")]))
    evaluate(direct_alice, owner, nonce)
    assert calls == []
    codes = {f["reason_code"] for f in rg.get_review(owner, nonce)["findings"]}
    assert codes <= {"INTERNAL_CONTRADICTION", "PROMOTIONAL_CONTENT", "SPAM_LIKE_CONTENT", "OFF_TOPIC_CONTENT"}


def test_source_has_no_web_or_independent_source_vocabulary():
    code = open("contracts/ReviewGuard.py", encoding="utf-8").read()
    for forbidden in ("nondet.web", "web.render", "web.request", "corroborat", "independent source"):
        assert forbidden not in code
