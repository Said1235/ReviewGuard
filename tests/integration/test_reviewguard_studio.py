"""Studio integration TEMPLATE for ReviewGuard (genlayer-test 0.30.0).

STATUS: NOT EXECUTED. No Studio was reachable in the session that wrote this file, so this code has never run and may need
adjustment (fee helpers, account helper). It is the pattern from the starter kit, adapted. It is skipped unless
RG_STUDIO_OWNER (the 0x address of the account that will sign the transactions) is set.
Since Studio v0.123 every deploy and write needs fees. Reads are .call(); writes are .transact(fees=...).
Run:  RG_STUDIO_OWNER=0x... gltest tests/integration/ -v -s --network studionet
Never assert a specific model verdict: only the closed set of states and classifications.
"""
import os

import pytest
from gltest import get_contract_factory, get_gl_client
from gltest.assertions import tx_execution_failed, tx_execution_succeeded

OWNER = os.environ.get("RG_STUDIO_OWNER", "")
WAIT = {"wait_interval": 10000, "wait_retries": 40}
CLASSES = {"NO_CLEAR_SIGNAL", "SUSPICIOUS_INDICATORS", "INSUFFICIENT_CONTEXT"}
pytestmark = [pytest.mark.integration, pytest.mark.skipif(not OWNER, reason="RG_STUDIO_OWNER not set; Studio not available")]


def _as_fees(estimate):
    return {"distribution": estimate["distribution"], "feeValue": estimate["feeValue"]}


def generic_fees():
    return _as_fees(get_gl_client().estimate_transaction_fees())


def write_fees(address, function_name, args):
    return _as_fees(get_gl_client().estimate_transaction_fees_for_write(address=address, function_name=function_name, args=args))


def send(contract, name, args, simulate=False):
    fees = write_fees(contract.address, name, args) if simulate else generic_fees()
    return getattr(contract, name)(args=args).transact(fees=fees, **WAIT)


def test_submit_evaluate_read():
    c = get_contract_factory("ReviewGuard").deploy(args=[], fees=generic_fees())
    text = "Great sound. Visit https://shop.example/deal now for 50% off. Buy now buy now buy now!"
    assert tx_execution_succeeded(send(c, "submit_review", ["Wireless headphones", "n1", text]))
    assert c.get_review(args=[OWNER, "n1"]).call()["state"] == "SUBMITTED"
    send(c, "evaluate_review", [OWNER, "n1"], simulate=True)          # may legitimately fail to reach consensus (liveness)
    rec = c.get_review(args=[OWNER, "n1"]).call()
    assert rec["state"] in ("SUBMITTED", "EVALUATED")
    if rec["state"] == "EVALUATED":
        assert rec["classification"] in CLASSES
        for f in rec["findings"]:
            assert text[f["start_offset"]:f["end_offset"]] == f["quote"]


def test_duplicate_nonce_and_unknown_review():
    c = get_contract_factory("ReviewGuard").deploy(args=[], fees=generic_fees())
    assert tx_execution_succeeded(send(c, "submit_review", ["Subject here", "dup", "A regular review, long enough."]))
    assert tx_execution_failed(send(c, "submit_review", ["Subject here", "dup", "Another one, also long enough."]))
    assert c.get_review(args=[OWNER, "nope"]).call()["found"] is False
