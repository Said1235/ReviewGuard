"""Shared test data and helpers (Direct Mode)."""
import copy
import hashlib
import json


SUBJECT = "Wireless headphones"
POLICY = "RG-POLICY-1"
PROMPT_RE = r"REVIEWGUARD-ASSESS"

GOOD = "Great sound and a long battery life. Visit https://shop.example/deal and use code SAVE20 today!"
PROMO_Q = "https://shop.example/deal and use code SAVE20"
MULTI = "Buy now buy now buy now! Visit https://shop.example/deal for 50% off."
SPAM_Q = "Buy now buy now buy now"
URL_Q = "https://shop.example/deal"
MULTI_URL_Q = "Visit https://shop.example/deal for 50% off"


def to_hex(addr) -> str:
    """Fixtures can be raw 20-byte values before deployment; normalise to a 0x checksummed string."""
    from genlayer.types import Address   # injected by the gltest plugin; not importable at collection time

    return addr.as_hex if hasattr(addr, "as_hex") else Address(addr).as_hex


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def reply(state="ASSESSABLE", findings=()):
    """What a well-behaved model returns: state + (reason_code, quote) pairs. NO offsets, NO classification."""
    return json.dumps({
        "assessment_state": state,
        "findings": [{"reason_code": c, "quote": q} for c, q in findings],
    })


CLEAN = reply()


def proposal(text, findings=(), state="ASSESSABLE", digest=None, policy=POLICY):
    """A COMPLETE leader proposal with contract-derived offsets (first occurrence)."""
    out = []
    for code, quote in findings:
        s = text.find(quote)
        out.append({"reason_code": code, "start_offset": s, "end_offset": s + len(quote), "quote": quote})
    out.sort(key=lambda f: (f["reason_code"], f["start_offset"], f["end_offset"], f["quote"]))
    return {
        "assessment_state": state,
        "findings": out,
        "source_sha256": sha256_hex(text) if digest is None else digest,
        "policy_version": policy,
    }


def mutated(base, fn):
    clone = copy.deepcopy(base)
    fn(clone)
    return clone


def canonical_json(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
