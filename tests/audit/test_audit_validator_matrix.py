"""Section 4 (tests A-L) adapted to ReviewGuard's ACTUAL schema:
   {assessment_state, findings[{reason_code,start_offset,end_offset,quote}], source_sha256, policy_version}.
   There is NO score, recommendation, summary, missing-item list or threshold: D, E, F(score), G are NOT APPLICABLE and
   the schema test below proves it. The only actionable threshold is findings>=1 (SUSPICIOUS_INDICATORS)."""
import copy

import pytest

from tests.audit.conftest import _UNSET
from tests.direct.helpers import CLEAN, MULTI, SUBJECT, proposal, reply, sha256_hex

PROMO = ("PROMOTIONAL_CONTENT", "Visit https://shop.example/deal for 50% off")
SPAM = ("SPAM_LIKE_CONTENT", "Buy now buy now buy now")
OFFT = ("OFF_TOPIC_CONTENT", "Buy now buy now buy now!")


def test_control_identical_leader_and_validator_agree(run):
    e, _ = run("CONTROL identical", MULTI, reply("ASSESSABLE", [PROMO, SPAM]), reply("ASSESSABLE", [SPAM, PROMO]), expect=True,
               note="validator output order differs; canonical form identical")
    assert e["canonical_comparison_equal"] is True


def test_A_leader_reports_finding_validator_reports_none(run):          # missing-item / finding contradiction
    e, _ = run("A finding vs none, same assessment_state", MULTI, reply("ASSESSABLE", [SPAM]), CLEAN)
    assert e["canonical_comparison_equal"] is False and e["validator_ran_llm"]


def test_A_reverse_leader_clean_validator_finds_signal(run):           # crossing the only actionable threshold 0 -> 1
    run("A' none vs finding (threshold 0->1)", MULTI, CLEAN, reply("ASSESSABLE", [SPAM]))


def test_B_detected_field_set_difference(run):
    run("B findings {PROMO,SPAM} vs {PROMO}", MULTI, reply("ASSESSABLE", [PROMO, SPAM]), reply("ASSESSABLE", [PROMO]))


def test_C_different_finding_sets_same_classification(run):
    e, _ = run("C {PROMO,SPAM} vs {PROMO,OFF_TOPIC} (both SUSPICIOUS_INDICATORS)", MULTI,
               reply("ASSESSABLE", [PROMO, SPAM]), reply("ASSESSABLE", [PROMO, OFFT]))
    assert e["stored_classification"] == "SUSPICIOUS_INDICATORS"


def test_C2_same_code_same_start_different_end(run):
    run("C2 same reason, same start, longer quote", MULTI, reply("ASSESSABLE", [PROMO]),
        reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", PROMO[1] + ".")]))


def test_C3_same_findings_different_assessment_state(run):
    run("C3 ASSESSABLE vs INSUFFICIENT", MULTI, CLEAN, reply("INSUFFICIENT"))


@pytest.mark.parametrize("extra", ["score", "recommendation", "summary", "missing_items", "classification", "confidence"])
def test_D_E_F_G_no_such_field_exists_and_extras_are_rejected(rg, mod, run, extra, log):
    """NOT APPLICABLE tests (recommendations / score / threshold / summary): the schema cannot carry them, and a model that
    tries is rejected by the validator."""
    import json
    bad = json.dumps({"assessment_state": "ASSESSABLE", "findings": [], extra: 80})
    e, _ = run(f"D/E/F/G model adds '{extra}'", MULTI, CLEAN, bad)
    assert e["validator_independent_result"].startswith("RAISED")
    assert not ({"score", "recommendation", "summary", "missing_items", "confidence"} & set(mod.RESULT_KEYS))


def test_H_leader_result_with_extra_or_missing_fields(run):
    base = proposal(MULTI, [PROMO])
    cases = {
        "extra top-level 'score'": dict(base, score=80),
        "extra top-level 'recommendation'": dict(base, recommendation="require authorization"),
        "missing 'policy_version'": {k: v for k, v in base.items() if k != "policy_version"},
        "missing 'findings'": {k: v for k, v in base.items() if k != "findings"},
        "extra key inside a finding": dict(base, findings=[dict(base["findings"][0], severity="HIGH")]),
        "missing key inside a finding": dict(base, findings=[{k: v for k, v in base["findings"][0].items() if k != "quote"}]),
    }
    for name, lr in cases.items():
        e, _ = run("H " + name, MULTI, reply("ASSESSABLE", [PROMO]), leader_result=lr)
        assert not e["validator_ran_llm"], "invalid leader proposal must be rejected before any LLM work"


def test_I_duplicate_findings(run):
    base = proposal(MULTI, [PROMO])
    e, _ = run("I leader proposal duplicates a finding", MULTI, reply("ASSESSABLE", [PROMO]),
               leader_result=dict(base, findings=base["findings"] * 2))
    assert not e["validator_ran_llm"]
    two_codes_same = reply("ASSESSABLE", [PROMO, ("PROMOTIONAL_CONTENT", "https://shop.example/deal")])
    e, _ = run("I' validator LLM returns two findings with the same reason_code", MULTI, reply("ASSESSABLE", [PROMO]), two_codes_same)
    assert e["validator_independent_result"].startswith("RAISED")


def test_J_wrong_source_commitment(run):
    other = "A completely different review text that was never submitted by this owner."
    base = proposal(MULTI, [PROMO])
    run("J digest of another text", MULTI, reply("ASSESSABLE", [PROMO]), leader_result=dict(base, source_sha256=sha256_hex(other)))
    run("J digest all zeros", MULTI, reply("ASSESSABLE", [PROMO]), leader_result=dict(base, source_sha256="0" * 64))
    run("J leader analysed a different text (self-consistent for THAT text)", MULTI, reply("ASSESSABLE", [PROMO]),
        leader_result=proposal(other, []))
    run("J uppercase digest", MULTI, reply("ASSESSABLE", [PROMO]), leader_result=dict(base, source_sha256=base["source_sha256"].upper()))


def test_K_wrong_policy_version(run):
    base = proposal(MULTI, [PROMO])
    for v in ("RG-POLICY-2", "RG-POLICY-0", "", None, 1):
        run(f"K policy_version={v!r}", MULTI, reply("ASSESSABLE", [PROMO]), leader_result=dict(base, policy_version=v))


@pytest.mark.parametrize("junk", [None, "SUSPICIOUS_INDICATORS", 7, [], {}, {"assessment_state": "ASSESSABLE"}, b"x",
                                  {"assessment_state": "ASSESSABLE", "findings": "none", "source_sha256": "0" * 64, "policy_version": "RG-POLICY-1"},
                                  {"assessment_state": ["ASSESSABLE"], "findings": [], "source_sha256": 1, "policy_version": 2}])
def test_L_malformed_leader_result(run, junk):
    e, _ = run(f"L malformed leader result {junk!r}"[:90], MULTI, reply("ASSESSABLE", [PROMO]), leader_result=junk)
    assert not e["validator_ran_llm"]


def test_stored_object_is_the_agreed_leader_result_not_a_local_substitute(rg, run, direct_alice, log):
    """Question 'final stored object is the agreed leader result'."""
    e, stored = run("STORE leader result is what is stored", MULTI, reply("ASSESSABLE", [PROMO, SPAM]),
                    reply("ASSESSABLE", [PROMO, SPAM]), expect=True)
    from tests.direct.helpers import to_hex
    rec = rg.get_review(to_hex(direct_alice), "c1")
    assert rec["findings"] == stored["findings"] and rec["assessment_state"] == stored["assessment_state"]
    assert rec["source_sha256"] == stored["source_sha256"] == sha256_hex(MULTI)
