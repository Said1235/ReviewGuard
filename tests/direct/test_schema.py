"""PART 14.2 / 7 / 6.4 - strict schema, evidence-at-offsets, canonical form, LLM-output parsing.
These exercise the pure helpers of the contract module directly (no consensus needed)."""
import pytest

from tests.direct.helpers import (GOOD, MULTI, MULTI_URL_Q, POLICY, SPAM_Q, URL_Q, mutated, proposal, sha256_hex)

TEXT = "Love it! Visit https://shop.example/deal now. Truly great sound, would buy again."
DIGEST = sha256_hex(TEXT)
QUOTE = "https://shop.example/deal"
BASE = proposal(TEXT, [("PROMOTIONAL_CONTENT", QUOTE)])


def canon(mod, value, text=TEXT):
    return mod._canonicalize(value, text, sha256_hex(text))


# ---- valid combinations -----------------------------------------------------------------------------------------
def test_assessable_without_findings_is_valid(mod):
    out = canon(mod, proposal(TEXT))
    assert out["assessment_state"] == "ASSESSABLE" and out["findings"] == []


def test_assessable_with_one_finding_is_valid_and_offsets_are_exact(mod):
    out = canon(mod, BASE)
    f = out["findings"][0]
    assert TEXT[f["start_offset"]:f["end_offset"]] == f["quote"] == QUOTE


def test_insufficient_without_findings_is_valid(mod):
    assert canon(mod, proposal(TEXT, state="INSUFFICIENT"))["assessment_state"] == "INSUFFICIENT"


def test_canonical_result_has_exactly_the_decision_bearing_fields(mod):
    out = canon(mod, BASE)
    assert set(out) == {"assessment_state", "findings", "source_sha256", "policy_version"}
    assert set(out["findings"][0]) == {"reason_code", "start_offset", "end_offset", "quote"}
    assert out["source_sha256"] == DIGEST and out["policy_version"] == POLICY


def test_findings_are_sorted_deterministically_whatever_the_input_order(mod):
    a = proposal(MULTI, [("SPAM_LIKE_CONTENT", SPAM_Q), ("PROMOTIONAL_CONTENT", MULTI_URL_Q)])
    b = mutated(a, lambda r: r["findings"].reverse())
    assert a["findings"] != b["findings"]
    ca, cb = canon(mod, a, MULTI), canon(mod, b, MULTI)
    assert ca == cb and [f["reason_code"] for f in ca["findings"]] == ["PROMOTIONAL_CONTENT", "SPAM_LIKE_CONTENT"]


# ---- every malformed proposal is rejected ----------------------------------------------------------------------
def set_(path, value):
    def fn(r):
        target = r
        for p in path[:-1]:
            target = target[p]
        target[path[-1]] = value
    return fn


def drop(path):
    def fn(r):
        target = r
        for p in path[:-1]:
            target = target[p]
        del target[path[-1]]
    return fn


F0 = ["findings", 0]
BAD_PROPOSALS = {
    "unknown_state": set_(["assessment_state"], "MAYBE"),
    "state_wrong_type": set_(["assessment_state"], None),
    "state_lowercase": set_(["assessment_state"], "assessable"),
    "unknown_reason_code": set_(F0 + ["reason_code"], "FAKE_REVIEW"),
    "reason_code_lowercase": set_(F0 + ["reason_code"], "promotional_content"),
    "missing_reason_code": drop(F0 + ["reason_code"]),
    "missing_start": drop(F0 + ["start_offset"]),
    "missing_end": drop(F0 + ["end_offset"]),
    "missing_quote": drop(F0 + ["quote"]),
    "empty_quote": set_(F0 + ["quote"], ""),
    "whitespace_quote": set_(F0 + ["quote"], " " * 25),
    "negative_start": set_(F0 + ["start_offset"], -1),
    "end_not_after_start": set_(F0 + ["end_offset"], BASE["findings"][0]["start_offset"]),
    "end_beyond_source": set_(F0 + ["end_offset"], 10_000),
    "start_wrong_valid_looking": set_(F0 + ["start_offset"], BASE["findings"][0]["start_offset"] + 1),
    "bool_start": set_(F0 + ["start_offset"], True),
    "bool_end": set_(F0 + ["end_offset"], True),
    "float_offset": set_(F0 + ["start_offset"], float(BASE["findings"][0]["start_offset"])),
    "string_offset": set_(F0 + ["start_offset"], str(BASE["findings"][0]["start_offset"])),
    "quote_wrong_type": set_(F0 + ["quote"], 123),
    "nested_object_in_finding": set_(F0 + ["quote"], {"nested": QUOTE}),
    "extra_finding_field": set_(F0 + ["severity"], "high"),
    "extra_top_field_classification": set_(["classification"], "NO_CLEAR_SIGNAL"),
    "extra_top_field_score": set_(["score"], 7),
    "extra_top_field_summary": set_(["summary"], "looks fine"),
    "missing_findings": drop(["findings"]),
    "missing_state": drop(["assessment_state"]),
    "missing_digest": drop(["source_sha256"]),
    "missing_policy": drop(["policy_version"]),
    "findings_not_a_list": set_(["findings"], "PROMOTIONAL_CONTENT"),
    "findings_a_dict": set_(["findings"], {"0": BASE["findings"][0]}),
    "finding_not_a_dict": set_(["findings"], ["PROMOTIONAL_CONTENT"]),
    "digest_wrong": set_(["source_sha256"], "0" * 64),
    "digest_uppercase": set_(["source_sha256"], DIGEST.upper()),
    "digest_wrong_type": set_(["source_sha256"], 7),
    "policy_wrong_version": set_(["policy_version"], "RG-POLICY-2"),
    "policy_empty": set_(["policy_version"], ""),
    "insufficient_with_findings": set_(["assessment_state"], "INSUFFICIENT"),
    "duplicate_finding": lambda r: r["findings"].append(dict(r["findings"][0])),
    "duplicate_code_other_quote": lambda r: r["findings"].append({
        "reason_code": "PROMOTIONAL_CONTENT", "start_offset": 0, "end_offset": 8, "quote": TEXT[:8]}),
}


@pytest.mark.parametrize("name", sorted(BAD_PROPOSALS))
def test_malformed_proposal_is_rejected(mod, name):
    with pytest.raises(mod._Reject):
        canon(mod, mutated(BASE, BAD_PROPOSALS[name]))


@pytest.mark.parametrize("value", [None, [], "x", 7, True, [BASE], {}])
def test_non_dict_or_empty_result_is_rejected(mod, value):
    with pytest.raises(mod._Reject):
        canon(mod, value)


def test_too_short_quote_rejected_at_each_length_below_minimum(mod):
    for n in range(1, 8):
        start = TEXT.find(QUOTE)
        short = proposal(TEXT)
        short["findings"] = [{"reason_code": "PROMOTIONAL_CONTENT", "start_offset": start,
                              "end_offset": start + n, "quote": TEXT[start:start + n]}]
        with pytest.raises(mod._Reject):
            canon(mod, short)


def test_minimum_quote_length_accepted(mod):
    start = TEXT.find(QUOTE)
    ok = proposal(TEXT)
    ok["findings"] = [{"reason_code": "PROMOTIONAL_CONTENT", "start_offset": start,
                       "end_offset": start + 8, "quote": TEXT[start:start + 8]}]
    assert canon(mod, ok)["findings"][0]["quote"] == TEXT[start:start + 8]


def test_quote_length_upper_bound(mod):
    long_text = "word " * 120                                    # 600 chars
    exact = proposal(long_text, [("SPAM_LIKE_CONTENT", long_text[:200])])
    assert canon(mod, exact, long_text)["findings"][0]["end_offset"] == 200
    too_long = proposal(long_text, [("SPAM_LIKE_CONTENT", long_text[:201])])
    with pytest.raises(mod._Reject):
        canon(mod, too_long, long_text)


def test_quote_that_appears_elsewhere_but_not_at_its_offsets_is_rejected(mod):
    # the quote exists in the text, but the claimed offsets point at DIFFERENT text of the same length
    wrong = mutated(BASE, set_(F0 + ["start_offset"], 0))
    wrong["findings"][0]["end_offset"] = len(QUOTE)
    assert QUOTE in TEXT and TEXT[0:len(QUOTE)] != QUOTE
    with pytest.raises(mod._Reject):
        canon(mod, wrong)


def test_offset_must_be_the_first_occurrence(mod):
    text = "Please use code SAVE20 now. Really, use code SAVE20 again."
    quote = "use code SAVE20"
    second = text.rfind(quote)
    assert second != text.find(quote)
    forged = proposal(text)
    forged["findings"] = [{"reason_code": "PROMOTIONAL_CONTENT", "start_offset": second,
                           "end_offset": second + len(quote), "quote": quote}]
    assert text[second:second + len(quote)] == quote              # a real substring, but NOT canonical
    with pytest.raises(mod._Reject):
        canon(mod, forged, text)


# ---- offsets are Unicode code points: emoji, combining characters, newlines --------------------------------------
@pytest.mark.parametrize("prefix", ["😀😀😀 ", "éé ", "line1\nline2\r\n", "日本語 ", "👨‍👩‍👧 "])
def test_offsets_are_code_point_indices(mod, prefix):
    text = prefix + "Visit https://shop.example/deal today for the best price."
    p = proposal(text, [("PROMOTIONAL_CONTENT", "Visit https://shop.example/deal today")])
    out = mod._canonicalize(p, text, sha256_hex(text))
    f = out["findings"][0]
    assert f["start_offset"] == len(prefix) and text[f["start_offset"]:f["end_offset"]] == f["quote"]


def test_quote_spanning_emoji_and_combining_characters(mod):
    text = "Amazing 😀 café́ deal 😀 buy now at https://x.example/y please"
    quote = "😀 café́ deal 😀"
    out = mod._canonicalize(proposal(text, [("SPAM_LIKE_CONTENT", quote)]), text, sha256_hex(text))
    assert out["findings"][0]["quote"] == quote


# ---- LLM reply parsing (text in -> strict object out) -----------------------------------------------------------
GOOD_REPLY = '{"assessment_state": "ASSESSABLE", "findings": []}'


def test_valid_reply_parses(mod):
    assert mod._parse_llm_reply(GOOD_REPLY) == {"assessment_state": "ASSESSABLE", "findings": []}


@pytest.mark.parametrize("reply", [
    "", "   ", "I cannot comply", "{", '{"assessment_state": "ASSESSABLE", "findings": [',          # truncated
    '{"assessment_state": "ASSESSABLE", "findings": []', "[]", "null", "7", '"text"', "true",
    '{"assessment_state": "ASSESSABLE", "findings": [], }',                                          # trailing comma
    "{'assessment_state': 'ASSESSABLE', 'findings': []}",                                            # single quotes
    '{"assessment_state": "ASSESSABLE", "findings": []} trailing words',
    "Sure! " + GOOD_REPLY,
])
def test_invalid_or_non_object_reply_rejected(mod, reply):
    with pytest.raises(mod._Reject):
        mod._parse_llm_reply(reply)


def test_duplicate_keys_in_reply_rejected(mod):
    with pytest.raises(mod._Reject):
        mod._parse_llm_reply('{"assessment_state": "INSUFFICIENT", "assessment_state": "ASSESSABLE", "findings": []}')


def test_one_surrounding_code_fence_is_tolerated_but_only_one(mod):
    assert mod._parse_llm_reply("```json\n" + GOOD_REPLY + "\n```")["findings"] == []
    assert mod._parse_llm_reply("```\n" + GOOD_REPLY + "\n```")["findings"] == []
    for bad in ("```json\n" + GOOD_REPLY, GOOD_REPLY + "\n```", "```" + GOOD_REPLY + "```"):
        with pytest.raises(mod._Reject):
            mod._parse_llm_reply(bad)


def test_code_fence_inside_a_quote_is_not_mangled(mod):
    reply = '{"assessment_state": "ASSESSABLE", "findings": [{"reason_code": "SPAM_LIKE_CONTENT", "quote": "a ``` b ``` c ```"}]}'
    assert "```" in mod._parse_llm_reply(reply)["findings"][0]["quote"]


def test_reply_size_is_bounded(mod):
    with pytest.raises(mod._Reject):
        mod._parse_llm_reply(GOOD_REPLY + " " * 4001)             # VALID json padded past the bound
    with pytest.raises(mod._Reject):
        mod._parse_llm_reply("x" * 4001)


@pytest.mark.parametrize("deep", ["[" * 3000 + "]" * 3000, '{"a":' * 2500 + "1" + "}" * 2500,
                                  '{"assessment_state": "ASSESSABLE", "findings": [[[[[]]]]]}'])
def test_deeply_nested_json_is_rejected_without_recursion_errors(mod, deep):
    with pytest.raises(mod._Reject):
        mod._parse_llm_reply(deep)


def test_brackets_inside_strings_do_not_count_as_nesting(mod):
    reply = '{"assessment_state": "ASSESSABLE", "findings": [{"reason_code": "SPAM_LIKE_CONTENT", "quote": "[[[[[[[[[["}]}'
    assert mod._parse_llm_reply(reply)["findings"][0]["quote"] == "[" * 10


@pytest.mark.parametrize("data", [
    {"assessment_state": "ASSESSABLE"},                                                    # missing findings
    {"findings": []},                                                                      # missing state
    {"assessment_state": "ASSESSABLE", "findings": [], "classification": "NO_CLEAR_SIGNAL"},
    {"assessment_state": "ASSESSABLE", "findings": [], "score": 3},
    {"assessment_state": "ASSESSABLE", "findings": [], "summary": "fine"},
    {"assessment_state": "ASSESSABLE", "findings": "none"},
    {"assessment_state": "ASSESSABLE", "findings": {"a": 1}},
    {"assessment_state": "ASSESSABLE", "findings": [1]},
    {"assessment_state": "ASSESSABLE", "findings": [{"reason_code": "SPAM_LIKE_CONTENT"}]},
    {"assessment_state": "ASSESSABLE", "findings": [{"reason_code": "SPAM_LIKE_CONTENT", "quote": 5}]},
    {"assessment_state": "ASSESSABLE", "findings": [{"reason_code": "SPAM_LIKE_CONTENT", "quote": "x" * 8,
                                                      "start_offset": 0}]},                # LLM offsets are NOT accepted
    {"assessment_state": "ASSESSABLE", "findings": [{"reason_code": "SPAM_LIKE_CONTENT", "quote": "x" * 8}] * 5},
])
def test_llm_object_with_wrong_shape_is_rejected(mod, data):
    with pytest.raises(mod._Reject):
        mod._canonicalize(mod._proposal_from_llm(data, TEXT, DIGEST), TEXT, DIGEST)


def test_fabricated_evidence_is_rejected(mod):
    data = {"assessment_state": "ASSESSABLE",
            "findings": [{"reason_code": "PROMOTIONAL_CONTENT", "quote": "this sentence is not in the review"}]}
    with pytest.raises(mod._Reject):
        mod._proposal_from_llm(data, TEXT, DIGEST)


def test_offsets_come_from_the_contract_not_from_the_model(mod):
    data = {"assessment_state": "ASSESSABLE", "findings": [{"reason_code": "PROMOTIONAL_CONTENT", "quote": QUOTE}]}
    out = mod._canonicalize(mod._proposal_from_llm(data, TEXT, DIGEST), TEXT, DIGEST)
    assert out["findings"][0]["start_offset"] == TEXT.find(QUOTE)


def test_classification_is_derived_by_the_contract(mod):
    assert mod._derive_classification("INSUFFICIENT", 0) == "INSUFFICIENT_CONTEXT"
    assert mod._derive_classification("ASSESSABLE", 0) == "NO_CLEAR_SIGNAL"
    assert mod._derive_classification("ASSESSABLE", 1) == "SUSPICIOUS_INDICATORS"
    assert mod._derive_classification("ASSESSABLE", 4) == "SUSPICIOUS_INDICATORS"
