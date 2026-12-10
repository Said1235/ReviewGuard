"""I-17 (no false corroboration) and I-18 (no unsupported fraud/authenticity/identity/purchase claim)."""
import json

import pytest

from tests.direct.helpers import CLEAN, PROMPT_RE, reply

MANY_URLS = ("Great. https://a.example/x https://b.example/y https://c.example/z and again https://a.example/x "
             "https://b.example/y buy now buy now buy now")
CLAIM_WORDS = ("fake", "authentic", "genuine", "fraud", "proven", "proof of", "verified purchase", "same author",
               "same person", "bot", "corroborat", "independent source", "confidence", "score")


def public_strings(rec):
    """Every string the contract authored (excludes echoes of caller text: subject, text, quotes, owner, nonce, key)."""
    skip = {"subject", "text", "owner", "nonce", "key", "source_sha256", "result_hash"}
    out = [str(v) for k, v in rec.items() if k not in skip and not isinstance(v, (list, dict, bool))]
    for f in rec.get("findings", []):
        out += [f["reason_code"]]
    return out


def test_many_urls_or_repeated_text_are_one_finding_not_independent_evidence(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "m1", MANY_URLS)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", "https://a.example/x https://b.example/y")]))
    evaluate(direct_alice, owner, nonce)
    rec = rg.get_review(owner, nonce)
    assert [f["reason_code"] for f in rec["findings"]] == ["PROMOTIONAL_CONTENT"]       # one code => one finding
    assert not {"count", "occurrences", "sources", "corroboration", "confidence", "score"} & set(rec)
    assert not {"count", "occurrences", "sources", "corroboration"} & set(rec["findings"][0])


def test_a_model_cannot_multiply_one_signal_into_several_findings(direct_vm, rg, submit, evaluate, direct_alice):
    owner, nonce = submit(direct_alice, "m1", MANY_URLS)
    direct_vm.mock_llm(PROMPT_RE, reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", "https://a.example/x https://b.example/y"),
                                                        ("PROMOTIONAL_CONTENT", "https://c.example/z and again")]))
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("LLM_ERROR"):
        rg.evaluate_review(owner, nonce)
    assert rg.get_review(owner, nonce)["state"] == "SUBMITTED"


def test_identical_texts_from_two_owners_stay_unlinked(direct_vm, rg, submit, evaluate, direct_alice, direct_bob):
    oa, na = submit(direct_alice, "same", MANY_URLS)
    ob, nb = submit(direct_bob, "same", MANY_URLS)
    direct_vm.mock_llm(PROMPT_RE, CLEAN)
    evaluate(direct_alice, oa, na)
    a, b = rg.get_review(oa, na), rg.get_review(ob, nb)
    assert a["source_sha256"] == b["source_sha256"] and a["key"] != b["key"]
    assert b["state"] == "SUBMITTED" and b["classification"] == ""                     # no cross-record inference
    assert not {"duplicates", "related", "similar", "linked"} & (set(a) | set(b))


@pytest.mark.parametrize("llm", [CLEAN, reply("INSUFFICIENT"), reply("ASSESSABLE", [("SPAM_LIKE_CONTENT", "buy now buy now buy now")])])
def test_no_output_ever_claims_fraud_authenticity_identity_or_purchase(direct_vm, rg, submit, evaluate, direct_alice, llm):
    owner, nonce = submit(direct_alice, "c1", MANY_URLS)
    before = rg.get_review(owner, nonce)
    direct_vm.mock_llm(PROMPT_RE, llm)
    evaluate(direct_alice, owner, nonce)
    for rec in (before, rg.get_review(owner, nonce), rg.get_policy()):
        assert "NOT proof" in rec["notice"] and "fake or authentic" in rec["notice"]
        blob = " ".join(public_strings(rec)).replace(rec["notice"], "").lower()
        for w in CLAIM_WORDS:
            assert w not in blob, (w, blob)
    assert rg.get_review(owner, nonce)["classification"] in {"NO_CLEAR_SIGNAL", "SUSPICIOUS_INDICATORS", "INSUFFICIENT_CONTEXT"}


def test_the_contract_cannot_emit_a_verdict_outside_the_three_classifications(mod):
    for state in ("ASSESSABLE", "INSUFFICIENT"):
        for n in range(0, 5):
            assert mod._derive_classification(state, n) in {"NO_CLEAR_SIGNAL", "SUSPICIOUS_INDICATORS", "INSUFFICIENT_CONTEXT"}
    names = {n for n in dir(mod) if n.isupper()}
    assert not {n for n in names if any(w in n for w in ("FRAUD", "FAKE", "AUTHENTIC", "VERIFIED", "GENUINE"))}
