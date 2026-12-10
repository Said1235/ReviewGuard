"""PART 14.1 / 14.6 / 14.7 - deterministic submission, record identity, bounds and hostile input."""
import hashlib

import pytest

from tests.direct.helpers import GOOD, SUBJECT, to_hex


def get(rg, owner_hex, nonce):
    return rg.get_review(owner_hex, nonce)


# ---- constructor / initial state -------------------------------------------------------------------------------
def test_constructor_takes_no_arguments_and_starts_empty(rg, direct_alice):
    assert get(rg, to_hex(direct_alice), "n1") == {
        "found": False,
        "key": to_hex(direct_alice) + ":n1",
        "notice": rg.get_policy()["notice"],
    }


def test_policy_is_fixed_and_exposes_exactly_three_classifications(rg):
    p = rg.get_policy()
    assert p["policy_version"] == "RG-POLICY-1"
    assert p["classifications"] == ["NO_CLEAR_SIGNAL", "SUSPICIOUS_INDICATORS", "INSUFFICIENT_CONTEXT"]
    assert p["reason_codes"] == ["INTERNAL_CONTRADICTION", "PROMOTIONAL_CONTENT", "SPAM_LIKE_CONTENT",
                                 "OFF_TOPIC_CONTENT"]
    assert "NOT proof" in p["notice"]                       # I-18: the limitation is part of stored metadata


# ---- valid submission, exact source and digest -----------------------------------------------------------------
def test_valid_submission_stores_exact_text_digest_and_policy(submit, rg, direct_alice):
    owner, nonce = submit(direct_alice, "n1", GOOD)
    rec = get(rg, owner, nonce)
    assert rec["found"] is True
    assert rec["text"] == GOOD                                              # exact original text
    assert rec["source_sha256"] == hashlib.sha256(GOOD.encode("utf-8")).hexdigest()
    assert rec["policy_version"] == "RG-POLICY-1"
    assert rec["state"] == "SUBMITTED"
    assert (rec["assessment_state"], rec["classification"], rec["findings"], rec["result_hash"]) == ("", "", [], "")
    assert rec["owner"] == owner and rec["nonce"] == "n1" and rec["subject"] == SUBJECT
    assert rec["key"] == owner + ":n1"


def test_submit_returns_the_exact_key(direct_vm, rg, direct_alice):
    with direct_vm.prank(direct_alice):
        assert rg.submit_review(SUBJECT, "k-1", GOOD) == to_hex(direct_alice) + ":k-1"


@pytest.mark.parametrize("text", [
    "Sonido excelente, batería duradera ñandú",
    "Emoji 😀👍🏽 family 👨‍👩‍👧 flag 🇪🇸 ok ok",
    "é combining acute and ä diaeresis in a normal sentence",
    "line one\nline two\r\nline three\tTabbed",
    "日本語のレビューです。音質がとても良いです。",
])
def test_unicode_text_is_stored_and_hashed_exactly(submit, rg, direct_alice, text):
    owner, nonce = submit(direct_alice, "u1", text)
    rec = get(rg, owner, nonce)
    assert rec["text"] == text
    assert rec["source_sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()


# ---- input validation boundaries ------------------------------------------------------------------------------
@pytest.mark.parametrize("text", ["", " ", "   ", "\n\t \r\n", "  　"])
def test_empty_or_whitespace_only_review_is_rejected(direct_vm, rg, direct_alice, text):
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("TEXT_EMPTY"):
        rg.submit_review(SUBJECT, "n1", text)


def test_review_length_boundary(direct_vm, rg, direct_alice, submit):
    submit(direct_alice, "max", "a" * 2000)                                   # exactly the maximum is accepted
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("TEXT_TOO_LONG"):
        rg.submit_review(SUBJECT, "over", "a" * 2001)                         # one character beyond


def test_utf8_byte_limit_boundary(direct_vm, rg, direct_alice, submit):
    submit(direct_alice, "bytes-ok", "é" * 2000)                              # 2000 chars, exactly 4000 bytes
    assert len(("é" * 1999 + "€").encode("utf-8")) == 4001
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("TEXT_TOO_LARGE"):
        rg.submit_review(SUBJECT, "bytes-over", "é" * 1999 + "€")             # 2000 chars but 4001 bytes


@pytest.mark.parametrize("subject", ["", "ab", "   ", "x" * 121, "bad\x00subject", "bad\nsubject"])
def test_invalid_subject_rejected(direct_vm, rg, direct_alice, subject):
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("BAD_SUBJECT"):
        rg.submit_review(subject, "n1", GOOD)


def test_subject_boundaries_accepted(submit, direct_alice):
    submit(direct_alice, "s3", GOOD, subject="abc")
    submit(direct_alice, "s120", GOOD, subject="x" * 120)


@pytest.mark.parametrize("nonce", ["", "x" * 65, "has space", "a:b", "ñ", "a/b", "a\nb", "0x1;"])
def test_invalid_nonce_rejected(direct_vm, rg, direct_alice, nonce):
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("BAD_NONCE"):
        rg.submit_review(SUBJECT, nonce, GOOD)


def test_nonce_boundary_accepted(submit, direct_alice):
    submit(direct_alice, "A" * 64, GOOD)
    submit(direct_alice, "Az09_-", GOOD)


@pytest.mark.parametrize("ch", ["\x00", "\x1b", "\x7f", "\u0085", "‮", "⁦"])
def test_forbidden_control_characters_rejected(direct_vm, rg, direct_alice, ch):
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("TEXT_FORBIDDEN_CHARS"):
        rg.submit_review(SUBJECT, "n1", "normal review text " + ch + " more text")


def test_many_control_characters_rejected(direct_vm, rg, direct_alice):
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("TEXT_FORBIDDEN_CHARS"):
        rg.submit_review(SUBJECT, "n1", "ok " + "\x00\x01\x02\x03" * 400)


def test_whitespace_controls_allowed(submit, direct_alice):
    submit(direct_alice, "ws", "line1\nline2\r\nline3\tend of review")


# ---- record identity, history, concurrency --------------------------------------------------------------------
def test_duplicate_nonce_same_owner_rejected_and_original_preserved(direct_vm, rg, direct_alice, submit):
    owner, _ = submit(direct_alice, "dup", GOOD)
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("NONCE_USED"):
        rg.submit_review(SUBJECT, "dup", "A completely different review text here.")
    assert get(rg, owner, "dup")["text"] == GOOD                               # never overwritten


def test_same_nonce_from_different_owners_does_not_collide(rg, submit, direct_alice, direct_bob):
    oa, _ = submit(direct_alice, "same", "Alice wrote this review about the product.")
    ob, _ = submit(direct_bob, "same", "Bob wrote this other review about it.")
    assert oa != ob
    assert get(rg, oa, "same")["text"].startswith("Alice")
    assert get(rg, ob, "same")["text"].startswith("Bob")
    assert get(rg, oa, "same")["owner"] == oa and get(rg, ob, "same")["owner"] == ob


def test_one_owner_many_reviews_overlapping_submissions_resolve_exactly(rg, submit, direct_alice):
    texts = {f"n{i}": f"Review number {i} about the product, written carefully." for i in range(6)}
    for nonce, text in texts.items():                                          # overlapping: nothing evaluated yet
        submit(direct_alice, nonce, text)
    owner = to_hex(direct_alice)
    for nonce, text in texts.items():
        rec = get(rg, owner, nonce)
        assert rec["text"] == text and rec["key"] == owner + ":" + nonce        # exact record, never "the latest"


def test_two_identical_reviews_from_different_owners_are_two_records(rg, submit, direct_alice, direct_bob):
    oa, _ = submit(direct_alice, "n1", GOOD)
    ob, _ = submit(direct_bob, "n1", GOOD)
    ra, rb = get(rg, oa, "n1"), get(rg, ob, "n1")
    assert ra["source_sha256"] == rb["source_sha256"] and ra["key"] != rb["key"]


def test_unknown_record_lookup_is_a_clear_not_found(rg, direct_alice, direct_bob, submit):
    submit(direct_alice, "n1", GOOD)
    out = get(rg, to_hex(direct_bob), "n1")                                    # another owner's namespace
    assert out["found"] is False and out["key"] == to_hex(direct_bob) + ":n1"
    assert get(rg, to_hex(direct_alice), "other")["found"] is False             # wrong nonce never falls back


@pytest.mark.parametrize("owner", ["", "0x123", "not an address", "0x" + "zz" * 20, "0x" + "ab" * 21,
                                   "AAAAAAAAAAAAAAAAAAAAAAAAAAA="])
def test_invalid_owner_argument_rejected(direct_vm, rg, owner):
    with direct_vm.expect_revert("BAD_OWNER"):
        rg.get_review(owner, "n1")


def test_lowercase_owner_resolves_to_the_same_record(rg, submit, direct_alice):
    owner, _ = submit(direct_alice, "n1", GOOD)
    assert get(rg, owner.lower(), "n1")["found"] is True


# ---- hostile input fails BEFORE any expensive operation -------------------------------------------------------
def test_hostile_300kb_markup_fails_before_any_expensive_work(direct_vm, rg, mod, monkeypatch, direct_alice, prompts):
    def boom(*a, **k):
        raise AssertionError("expensive operation reached for an oversized input")

    def scan_only_short(value, allow):                    # the <=120-char SUBJECT is scanned; the huge text never is
        assert len(value) <= 120, "forbidden-character scan reached the oversized text"
        return False

    monkeypatch.setattr(mod, "_has_forbidden_chars", scan_only_short)
    for name in ("_sha256_hex", "_build_prompt"):
        monkeypatch.setattr(mod, name, boom)
    hostile = "<script>alert('x')</script><b>" * 10_000
    assert len(hostile) >= 300_000
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("TEXT_TOO_LONG"):
        rg.submit_review(SUBJECT, "n1", hostile)
    assert prompts == []                                                       # no LLM call


@pytest.mark.parametrize("text", ["<b>" * 666, "\\" * 2000, '"' * 2000, "{" * 2000, "`" * 2000, "😀" * 1000])
def test_max_size_repetitive_inputs_are_bounded_and_accepted(submit, direct_alice, text):
    submit(direct_alice, "rep", text)                                          # bounded loops: done instantly


def test_failed_submission_leaves_no_record(direct_vm, rg, direct_alice):
    with direct_vm.prank(direct_alice), direct_vm.expect_revert("TEXT_EMPTY"):
        rg.submit_review(SUBJECT, "n1", "")
    assert get(rg, to_hex(direct_alice), "n1")["found"] is False
