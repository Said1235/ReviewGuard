"""Section 11: bounded input, rejected BEFORE expensive work, with measured wall-clock times (Direct Mode, in-process).
Times are indicative, not a gas measurement."""
import json
import time

import pytest

from tests.direct.helpers import CLEAN, PROMPT_RE, SUBJECT, reply, sha256_hex

BUDGET_S = 1.0
TIMINGS = []


def timed(log, label, fn):
    t0 = time.perf_counter()
    try:
        fn()
        outcome = "accepted"
    except Exception as e:           # noqa: BLE001
        outcome = "rejected: " + str(e)[:60]
    dt = time.perf_counter() - t0
    log({"case": "11 " + label, "seconds": round(dt, 4), "outcome": outcome})
    assert dt < BUDGET_S, (label, dt)
    return outcome


HOSTILE_HTML = ("<a " + "x" * 50 + "=\"" + "<" * 100 + "\" ") * 3000                      # ~ 400 KB of broken markup
CASES = {
    "300KB+ hostile markup": HOSTILE_HTML[:300_000],
    "repeated malformed tags": "<<<>>>/<script" * 4000,
    "long attribute value": "<a href=\"" + "A" * 50_000 + "\">",
    "many delimiters": "```\n" * 10_000,
    "excessive whitespace": " " * 100_000 + "x",
    "oversized unicode (4-byte)": "😀" * 100_000,
    "deeply nested brackets": "[" * 100_000,
    "one char above max": "a" * 2001,
    "one byte above max (4001 B / 2000 c)": "é" * 1999 + "😀",           # 3998 + 4 = 4002 bytes
    "empty": "",
    "whitespace only": " \n\t ",
}


@pytest.mark.parametrize("label", sorted(CASES))
def test_hostile_submission_is_rejected_fast_and_stores_nothing(direct_vm, rg, direct_alice, log, label):
    text = CASES[label]
    out = timed(log, f"submit {label}", lambda: _submit(direct_vm, rg, direct_alice, text))
    assert out.startswith("rejected")
    assert len(rg._instance.reviews) == 0


def _submit(direct_vm, rg, who, text):
    with direct_vm.prank(who):
        rg.submit_review(SUBJECT, "n1", text)


def test_maximum_allowed_inputs_are_accepted_and_evaluated_within_budget(direct_vm, rg, submit, evaluate, direct_alice, log):
    cases = {"2000 ASCII chars": "a" * 1990 + " Buy now!!", "2000 repeated 'ab '": "ab " * 666 + "ab",
             "1000 emoji (4000 bytes)": "😀" * 1000, "max newlines": "line\n" * 400}
    for i, (label, text) in enumerate(cases.items()):
        assert len(text) <= 2000 and len(text.encode()) <= 4000, label
        owner, nonce = submit(direct_alice, f"m{i}", text)
        direct_vm.mock_llm(PROMPT_RE, CLEAN)
        timed(log, f"evaluate max-size {label}", lambda: evaluate(direct_alice, owner, nonce))
        direct_vm.clear_mocks()
        assert rg.get_review(owner, nonce)["state"] == "EVALUATED"


def test_model_output_limits_are_enforced_before_parsing(mod, log):
    text = "Buy now buy now buy now! Visit https://shop.example/deal for 50% off."
    digest = sha256_hex(text)
    big = {
        "4001-char reply": "x" * 4001,
        "deep nesting (depth 5)": '{"assessment_state":"ASSESSABLE","findings":[[[[[]]]]]}',
        "100k-deep brackets": "[" * 100_000,
        "5 findings": reply("ASSESSABLE", [("SPAM_LIKE_CONTENT", "Buy now buy now buy now")] * 5),
        "oversized quote (201 chars)": reply("ASSESSABLE", [("SPAM_LIKE_CONTENT", "B" * 201)]),
        "huge number literal": '{"assessment_state":"ASSESSABLE","findings":[],"n":' + "9" * 3000 + "}",
    }
    for label, llm in big.items():
        def go():
            mod._proposal_from_llm(mod._parse_llm_reply(llm), text, digest)
        out = timed(log, f"parse model output: {label}", go)
        assert out.startswith("rejected"), label


def test_no_regex_no_while_and_no_recursion_in_the_contract():
    """Structural proof for the complexity argument: no `re`, no `while`, no recursive function; the only loops are `for`
    loops over inputs already capped by constants (checked in the tests above with measured times)."""
    import ast
    import pathlib

    tree = ast.parse(pathlib.Path("contracts/ReviewGuard.py").read_text())
    imports = {a.name for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
    imports |= {n.module for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
    assert "re" not in imports and "regex" not in imports
    assert not [n for n in ast.walk(tree) if isinstance(n, ast.While)]
    for fn in [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)]:
        calls = {c.func.id for c in ast.walk(fn) if isinstance(c, ast.Call) and isinstance(c.func, ast.Name)}
        assert fn.name not in calls, f"{fn.name} is directly recursive"


def test_length_check_precedes_the_character_scan_deterministically(direct_vm, rg, mod, direct_alice, monkeypatch):
    """Second-review gap: a wall-clock budget cannot detect a reordered O(n) scan. Count calls instead."""
    calls = []
    orig = mod._has_forbidden_chars
    monkeypatch.setattr(mod, "_has_forbidden_chars", lambda v, w: (calls.append(len(v)), orig(v, w))[1])
    with direct_vm.prank(direct_alice):
        with pytest.raises(Exception):
            rg.submit_review(SUBJECT, "n1", "a" * 300_000)
    # only the (short) subject may have been scanned; the 300 KB text must never reach the scanner
    assert all(n <= 200 for n in calls), calls
    assert len(rg._instance.reviews) == 0


# Characters that render as nothing (or alter rendering) but are NOT rejected by _has_forbidden_chars.
# Confirmed by the independent second review and re-confirmed in the audit. This documents finding N-1 (LOW);
# if the contract is hardened later, this test must be flipped to expect rejection.
UNREJECTED_INVISIBLES = [0xFE0F, 0xE0100, 0x00AD, 0x034F, 0x3164, 0xFFA0, 0x2800, 0x180B, 0xFFF9, 0x2065, 0x1D173]


@pytest.mark.parametrize("cp", UNREJECTED_INVISIBLES, ids=lambda c: f"U+{c:04X}")
def test_N1_invisible_characters_outside_the_blocklist_are_currently_accepted(direct_vm, rg, direct_alice, log, cp):
    with direct_vm.prank(direct_alice):
        rg.submit_review(SUBJECT, "n1", "good" + chr(cp) + " product")
    stored = list(rg._instance.reviews.values())[0]
    assert chr(cp) in str(stored.text)
    log({"case": "N-1 invisible char accepted", "codepoint": f"U+{cp:04X}", "accepted": True})
