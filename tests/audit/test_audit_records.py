"""Section 7 (record identity / concurrency), 13 (storage) and 14 (authorization)."""
import pytest

from tests.direct.helpers import CLEAN, MULTI, PROMPT_RE, SUBJECT, reply, sha256_hex, to_hex

PROMO = ("PROMOTIONAL_CONTENT", "Visit https://shop.example/deal for 50% off")
SPAM = ("SPAM_LIKE_CONTENT", "Buy now buy now buy now")
T1 = "First review: " + MULTI
T2 = "Second review, clean and calm. The battery lasts all day and the case feels solid."
T3 = "Third review: " + MULTI + " Again!"


def ev(direct_vm, rg, who, owner, nonce, llm):
    direct_vm.clear_mocks()
    direct_vm.mock_llm(PROMPT_RE, llm)
    with direct_vm.prank(who):
        rg.evaluate_review(owner, nonce)


def test_three_overlapping_submissions_from_one_wallet_and_out_of_order_evaluation(direct_vm, rg, submit, direct_alice, direct_bob, log):
    a = {n: submit(direct_alice, n, t)[0] for n, t in (("n1", T1), ("n2", T2), ("n3", T3))}
    b_owner, _ = submit(direct_bob, "n1", T2)                                   # other wallet, SAME nonce
    # evaluate out of order: n3, then n1 (fails), then n2, then retry n1
    ev(direct_vm, rg, direct_alice, a["n3"], "n3", reply("ASSESSABLE", [("PROMOTIONAL_CONTENT", "https://shop.example/deal")]))
    direct_vm.clear_mocks(); direct_vm.mock_llm(PROMPT_RE, "not json at all")
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("LLM_ERROR"):
        rg.evaluate_review(a["n1"], "n1")                                        # one submission FAILS while others succeed
    ev(direct_vm, rg, direct_alice, a["n2"], "n2", CLEAN)
    ev(direct_vm, rg, direct_alice, a["n1"], "n1", reply("ASSESSABLE", [SPAM]))   # retry
    got = {n: rg.get_review(a[n], n) for n in ("n1", "n2", "n3")}
    other = rg.get_review(b_owner, "n1")
    log({"case": "7 overlapping submissions + out-of-order + failure + retry",
         "results": {n: (r["classification"], [f["reason_code"] for f in r["findings"]], r["source_sha256"][:8]) for n, r in got.items()},
         "other_wallet_same_nonce": (other["state"], other["classification"])})
    assert got["n1"]["classification"] == "SUSPICIOUS_INDICATORS" and [f["reason_code"] for f in got["n1"]["findings"]] == ["SPAM_LIKE_CONTENT"]
    assert got["n2"]["classification"] == "NO_CLEAR_SIGNAL" and got["n2"]["findings"] == []
    assert [f["reason_code"] for f in got["n3"]["findings"]] == ["PROMOTIONAL_CONTENT"]
    for n, t in (("n1", T1), ("n2", T2), ("n3", T3)):
        assert got[n]["source_sha256"] == sha256_hex(t) and got[n]["text"] == t           # each result bound to ITS text
        assert got[n]["nonce"] == n and got[n]["owner"] == a[n]
    assert other["state"] == "SUBMITTED" and other["text"] == T2 and other["classification"] == ""   # untouched by alice's work


def test_two_wallets_evaluating_interleaved_never_cross_results(direct_vm, rg, submit, direct_alice, direct_bob):
    oa, _ = submit(direct_alice, "same", T1)
    ob, _ = submit(direct_bob, "same", T2)
    ev(direct_vm, rg, direct_bob, ob, "same", CLEAN)
    ev(direct_vm, rg, direct_alice, oa, "same", reply("ASSESSABLE", [PROMO]))
    a, b = rg.get_review(oa, "same"), rg.get_review(ob, "same")
    assert a["classification"] == "SUSPICIOUS_INDICATORS" and b["classification"] == "NO_CLEAR_SIGNAL"
    assert a["text"] == T1 and b["text"] == T2 and a["result_hash"] != b["result_hash"]


def test_duplicate_submission_and_wrong_identifier_reads(direct_vm, rg, submit, direct_alice, direct_bob, log):
    owner, _ = submit(direct_alice, "n1", T1)
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("NONCE_USED"):
        rg.submit_review(SUBJECT, "n1", T3)                                     # duplicate: no overwrite
    assert rg.get_review(owner, "n1")["text"] == T1
    for who, nonce in [(to_hex(direct_bob), "n1"), (owner, "n2"), (owner, "N1")]:   # wrong owner / wrong nonce / case-changed nonce
        assert rg.get_review(who, nonce)["found"] is False
    log({"case": "7 wrong record identifier reads", "result": "found=False for wrong owner, wrong nonce, case-changed nonce"})


def test_failed_submission_creates_no_record_while_others_succeed(direct_vm, rg, submit, direct_alice):
    submit(direct_alice, "ok1", T1)
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("TEXT_EMPTY"):
        rg.submit_review(SUBJECT, "bad", "   ")
    submit(direct_alice, "ok2", T2)
    owner = to_hex(direct_alice)
    assert rg.get_review(owner, "bad")["found"] is False
    assert rg.get_review(owner, "ok1")["found"] and rg.get_review(owner, "ok2")["found"]


def test_no_global_latest_state_and_no_list_diff_api(mod):
    import inspect
    src = inspect.getsource(mod)
    for needle in ("latest", "last_review", "last_result", "current_review", "get_reviews", "list_reviews", "reviews_of", "wallet"):
        assert needle not in src.lower().replace("latest_", "_x"), needle        # no shared-latest / wallet-list mechanism exists
    storage_fields = [n for n in mod.ReviewGuard.__annotations__]
    assert storage_fields == ["reviews"]                                         # the ONLY storage variable is the keyed map


def test_owner_spoofing_third_party_and_cross_owner_access(direct_vm, rg, submit, direct_alice, direct_bob, direct_charlie, log):
    owner, _ = submit(direct_alice, "n1", T1)             # NO LLM mock on purpose: a rejected caller must never reach the model
    for attacker in (direct_bob, direct_charlie):
        with direct_vm.prank(attacker), direct_vm.expect_revert("NOT_OWNER"):
            rg.evaluate_review(owner, "n1")
    # the owner of a NEW record is always the sender: there is no owner parameter in submit_review
    import inspect
    assert list(inspect.signature(type(rg._instance).submit_review).parameters)[1:] == ["subject", "nonce", "text"]
    with direct_vm.prank(direct_bob):
        rg.submit_review(SUBJECT, "n1", T3)
    assert rg.get_review(to_hex(direct_bob), "n1")["owner"] == to_hex(direct_bob)
    assert rg.get_review(owner, "n1")["text"] == T1 and rg.get_review(owner, "n1")["state"] == "SUBMITTED"
    log({"case": "14 authorization", "result": "non-owners rejected with NOT_OWNER; owner always msg.sender; reads are public by design"})


def test_no_privileged_role_or_configuration_surface(mod):
    import inspect
    public = [n for n, f in inspect.getmembers(mod.ReviewGuard, inspect.isfunction) if not n.startswith("_")]
    assert sorted(public) == ["evaluate_review", "get_policy", "get_review", "submit_review"]
    assert not any(n for n in public if n.startswith(("set_", "update_", "admin", "owner", "upgrade", "withdraw", "pause")))


def test_storage_is_public_by_design_privacy_note(rg, submit, direct_alice, direct_bob):
    """INFORMATIONAL: any account can read any record (text, subject, result). Not a defect, but a privacy property to document."""
    owner, _ = submit(direct_alice, "n1", T1)
    assert rg.get_review(owner, "n1")["text"] == T1                              # readable without being the owner (no prank needed)


def test_F02_subject_is_not_covered_by_the_source_commitment(direct_vm, rg, submit, direct_alice, prompts, log):
    """DOCUMENTS FINDING F-02 (LOW). source_sha256 / result_hash cover the review TEXT only. The SUBJECT also drives the verdict
    (OFF_TOPIC_CONTENT) and is placed in the prompt, but it is not committed: a changed stored subject is not detected by any
    check and the evaluation proceeds. No contract code path can change the subject after submission, so this requires storage
    corruption; it is a defence-in-depth gap, not an exploit."""
    owner, nonce = submit(direct_alice, "n1", T1)
    rg._instance.reviews[owner + ":" + nonce].subject = "A totally different subject"
    direct_vm.mock_llm(PROMPT_RE, CLEAN)
    with direct_vm.prank(direct_alice):
        rg.evaluate_review(owner, nonce)                      # NOT refused
    assert any("A totally different subject" in p for p in prompts)
    rec = rg.get_review(owner, nonce)
    assert rec["state"] == "EVALUATED" and rec["subject"] == "A totally different subject"      # get_review serves it as consistent
    log({"case": "F-02 subject tamper undetected", "evaluation_refused": False, "get_review_refused": False})
