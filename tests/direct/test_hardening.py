"""Tests added after mutation analysis: each one kills a mutant that the first suite let survive."""
import pytest

from tests.direct.helpers import MULTI, PROMPT_RE, proposal, reply, sha256_hex

PROMO = ("PROMOTIONAL_CONTENT", "Visit https://shop.example/deal for 50% off")


class Weird:
    pass


@pytest.fixture
def evaluated(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO]))
    evaluate(direct_alice, owner, nonce)
    return owner, nonce


@pytest.mark.parametrize("junk", [
    b"bytes-instead-of-result", {"assessment_state": b"x", "findings": [], "source_sha256": b"y", "policy_version": b"z"},
    {"assessment_state": "ASSESSABLE", "findings": [b"raw"], "source_sha256": "0" * 64, "policy_version": "RG-POLICY-1"},
    {1: 2}, {"assessment_state": 10 ** 40, "findings": [], "source_sha256": 1, "policy_version": 1},
])
def test_validator_returns_False_cleanly_never_raises_on_exotic_leader_values(direct_vm, evaluated, junk):
    """Fail-closed must be an explicit disagreement, not an accidental exception that depends on json.dumps."""
    assert direct_vm.run_validator(leader_result=junk) is False


def test_post_consensus_result_is_validated_again_before_any_write(direct_vm, rg, submit, direct_alice, mod,
                                                                    monkeypatch):
    """Defence in depth: even if the agreed value were malformed (buggy validator, SDK change), nothing is stored."""
    owner, nonce = submit(direct_alice, "n1", MULTI)
    good = proposal(MULTI, [PROMO])
    forged_values = [
        dict(good, classification="NO_CLEAR_SIGNAL"),
        dict(good, source_sha256="0" * 64),
        dict(good, assessment_state="INSUFFICIENT"),
        dict(good, findings=[dict(good["findings"][0], quote="not in the source text")]),
        {"assessment_state": "ASSESSABLE"},
        "NO_CLEAR_SIGNAL",
        None,
    ]
    for forged in forged_values:
        monkeypatch.setattr(mod.gl.vm, "run_nondet_default", lambda leader_fn, validator_fn, v=forged: v)
        with direct_vm.prank(direct_alice), direct_vm.expect_revert("EVALUATION_UNUSABLE"):
            rg.evaluate_review(owner, nonce)
        rec = rg.get_review(owner, nonce)
        assert rec["state"] == "SUBMITTED" and rec["classification"] == "" and rec["result_hash"] == ""


def test_bool_offset_is_rejected_even_though_False_equals_zero(mod):
    text = "Buy now buy now buy now! Visit us."
    result = proposal(text, [("SPAM_LIKE_CONTENT", text[:8])])
    assert result["findings"][0]["start_offset"] == 0 and result["findings"][0]["end_offset"] == 8
    mod._canonicalize(result, text, sha256_hex(text))                       # control: the int version is valid
    result["findings"][0]["start_offset"] = False                           # False == 0 but is not an int offset
    with pytest.raises(mod._Reject, match="OFFSET_TYPE"):
        mod._canonicalize(result, text, sha256_hex(text))


def test_offsets_are_code_points_through_the_full_llm_path(direct_vm, rg, submit, evaluate, direct_alice):
    """Evidence AFTER multi-byte characters: a byte-offset implementation would store the wrong offsets."""
    text = "Ünïcödé 😀 reseña: sehr gut! Visit https://shop.example/deal for 50% off today"
    quote = "Visit https://shop.example/deal for 50% off"
    owner, nonce = submit(direct_alice, "u1", text)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", quote)]))
    evaluate(direct_alice, owner, nonce)
    f = rg.get_review(owner, nonce)["findings"][0]
    assert f["start_offset"] == text.index(quote) < len(text.encode("utf-8")) - len(quote.encode("utf-8"))
    assert text.index(quote) != len(text[: text.index(quote)].encode("utf-8"))      # code points != bytes here
    assert f["end_offset"] - f["start_offset"] == len(quote)
    assert text[f["start_offset"]:f["end_offset"]] == quote


# ---- gaps found by the independent review -------------------------------------------------------------------------
def test_leader_result_with_same_code_and_start_but_different_end_and_quote_is_rejected(direct_vm, evaluated):
    """Validator reruns and finds the full quote; the leader's (valid, shorter) quote has the same start offset."""
    shorter = proposal(MULTI, [("PROMOTIONAL_CONTENT", "Visit https://shop.example/deal")])
    assert shorter["findings"][0]["start_offset"] == proposal(MULTI, [PROMO])["findings"][0]["start_offset"]
    assert direct_vm.run_validator(leader_result=shorter) is False
    assert direct_vm.run_validator(leader_result=proposal(MULTI, [PROMO])) is True       # control


def test_whitespace_only_quote_is_rejected(mod):
    text = "Nice product        really recommended to everyone I know."
    quote = " " * 8
    assert text.find(quote) >= 0 and len(quote) == 8
    result = proposal(text, [("SPAM_LIKE_CONTENT", quote)])
    with pytest.raises(mod._Reject, match="QUOTE_LENGTH"):
        mod._canonicalize(result, text, sha256_hex(text))
    llm = {"assessment_state": "ASSESSABLE", "findings": [{"reason_code": "SPAM_LIKE_CONTENT", "quote": quote}]}
    with pytest.raises(mod._Reject, match="QUOTE_LENGTH"):        # the full leader/validator path: propose THEN canonicalise
        mod._canonicalize(mod._proposal_from_llm(llm, text, sha256_hex(text)), text, sha256_hex(text))


def test_evaluate_refuses_a_record_whose_nonce_field_disagrees_with_its_key(direct_vm, rg, submit, direct_alice):
    owner, nonce = submit(direct_alice, "n1", MULTI)
    rg._instance.reviews[owner + ":" + nonce].nonce = "other"
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("RECORD_INCONSISTENT"):
        rg.evaluate_review(owner, nonce)


def test_stored_findings_string_is_the_canonical_json_and_hash_is_independently_reproducible(
        direct_vm, rg, submit, evaluate, direct_alice):
    """Non-ASCII evidence: pins the stored format and the hash input (ASCII-escaped canonical JSON)."""
    import json as j
    text = "Ünïcödé 😀 reseña: sehr gut! Visit https://shop.example/deal for 50% off today"
    quote = "reseña: sehr gut! Visit https"
    owner, nonce = submit(direct_alice, "u1", text)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", quote)]))
    evaluate(direct_alice, owner, nonce)
    raw = rg._instance.reviews[owner + ":" + nonce]
    s = text.index(quote)
    findings = [{"end_offset": s + len(quote), "quote": quote, "reason_code": "PROMOTIONAL_CONTENT", "start_offset": s}]
    assert raw.findings == j.dumps(findings, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    assert "\\u" in raw.findings and "reseña" not in raw.findings                    # ASCII-escaped on purpose
    canon = {"assessment_state": "ASSESSABLE", "findings": findings, "policy_version": "RG-POLICY-1",
             "source_sha256": sha256_hex(text)}
    expected = sha256_hex(j.dumps(canon, sort_keys=True, separators=(",", ":"), ensure_ascii=True))
    assert raw.result_hash == expected == rg.get_review(owner, nonce)["result_hash"]


@pytest.mark.parametrize("field,value", [
    ("result_hash", "0" * 64),
    ("source_sha256", "0" * 64),
    ("assessment_state", "INSUFFICIENT"),
    ("policy_version", "RG-POLICY-0"),
    ("classification", "INSUFFICIENT_CONTEXT"),
    ("text", MULTI.replace("Visit", "Vizit")),
])
def test_get_review_never_serves_a_tampered_evaluated_record(rg, evaluated, field, value):
    owner, nonce = evaluated
    assert rg.get_review(owner, nonce)["state"] == "EVALUATED"                          # control
    setattr(rg._instance.reviews[owner + ":" + nonce], field, value)
    with pytest.raises(Exception, match="RECORD_INCONSISTENT"):
        rg.get_review(owner, nonce)


@pytest.mark.parametrize("tamper", [
    lambda f: [dict(f[0], quote="Visit https://shop.example/deaL for 50% off")],         # quote != text at offsets
    lambda f: [dict(f[0], start_offset=f[0]["start_offset"] + 1, end_offset=f[0]["end_offset"] + 1)],
    lambda f: [dict(f[0], reason_code="APPROVED")],
    lambda f: f + f,                                                                     # duplicated finding
    lambda f: [],                                                                        # dropped finding
])
def test_get_review_never_serves_tampered_findings(rg, evaluated, tamper):
    import json as j
    owner, nonce = evaluated
    rec = rg._instance.reviews[owner + ":" + nonce]
    rec.findings = j.dumps(tamper(j.loads(rec.findings)), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    with pytest.raises(Exception, match="RECORD_INCONSISTENT"):
        rg.get_review(owner, nonce)


def test_get_review_refuses_findings_stored_in_non_canonical_order(direct_vm, rg, submit, evaluate, direct_alice):
    """Reordered findings still canonicalise to the same result and hash, but the STORED form must be canonical."""
    import json as j
    owner, nonce = submit(direct_alice, "two", MULTI)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [PROMO, ("SPAM_LIKE_CONTENT", "Buy now buy now buy now")]))
    evaluate(direct_alice, owner, nonce)
    rec = rg._instance.reviews[owner + ":" + nonce]
    stored = j.loads(rec.findings)
    assert len(stored) == 2 and rg.get_review(owner, nonce)["state"] == "EVALUATED"      # control
    rec.findings = j.dumps(list(reversed(stored)), sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    with pytest.raises(Exception, match="RECORD_INCONSISTENT"):
        rg.get_review(owner, nonce)
