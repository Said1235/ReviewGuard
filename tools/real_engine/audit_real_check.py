"""AUDIT-ONLY real-engine experiments (fake provider). Uses TEMPORARY mutated copies of the contract to observe how the REAL
executor treats (1) an unhandled exception inside the validator and (2) a failure between consensus and the final storage
write. The production contract is never modified. Run after:  source .real-engine/env.sh && services.py up --llm"""
import asyncio, json, os, pickle, shutil, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
import gvm_harness as h
from origin import calldata as gc
from origin.calldata import Address

A = Address("0x" + "11" * 20)
MODE = Path(os.environ["GVM_CFG"]) / "llm_mode.txt"
REVIEW = "Great sound and long battery. Visit https://shop.example/deal now for 50% off. Buy now buy now buy now!"
SRC = Path("contracts/ReviewGuard.py").read_text()
out = []


def cd(m, *a): return gc.encode({"": m, "args": list(a)})


async def call(sp, m, *a, write=False, is_sync=True, lpd=None):
    return await h._execute(sp, code=None, calldata=cd(m, *a), sender=A, apply_changes=write, is_sync=is_sync, leader_public_data=lpd)


async def fresh_contract(source, work):
    p = work / "M.py"; p.write_text(source)
    base = work / f"b{len(list(work.glob('b*.pickle')))}.pickle"; base.write_bytes(pickle.dumps(h.MockStorage()))
    r = await h._execute(base, code=p.read_bytes(), calldata=gc.encode({}), sender=A); assert r.result_kind.name == "RETURN", r
    r = await call(base, "submit_review", "Wireless headphones", "n1", REVIEW, write=True); assert r.result_kind.name == "RETURN", r.result_data
    return base, r.result_data.split(":")[0]


def rec(r): return r.result_data if isinstance(r.result_data, dict) else {}


async def main():
    work = Path(tempfile.mkdtemp())
    # ---- Experiment 1: unhandled exception inside validator_fn -------------------------------------------------------
    old = "mine = _run_assessment(prompt, text, digest)"
    assert old in SRC
    sp, owner = await fresh_contract(SRC, work)
    MODE.write_text("promo")
    lr = await call(sp, "evaluate_review", owner, "n1", is_sync=False)               # honest leader on the UNMODIFIED contract
    msp, mowner = await fresh_contract(SRC.replace(old, "raise ValueError('unhandled validator error')", 1), work)
    mv = await call(msp, "evaluate_review", mowner, "n1", is_sync=False, lpd=lr.result_leader_public_data)
    honest = await call(sp, "evaluate_review", owner, "n1", is_sync=False, lpd=lr.result_leader_public_data)
    print(f"EXP1 honest validator          : kind={honest.result_kind.name} disagreed={honest.disagreed}")
    print(f"EXP1 validator raises ValueError: kind={mv.result_kind.name} disagreed={mv.disagreed} data={str(mv.result_data)[:80]}")
    out.append(honest.disagreed is None and mv.disagreed is not None)
    # ---- Experiment 2: failure after consensus, before the last storage write --------------------------------------
    old2 = "rec.result_hash = _result_hash(canon)"
    assert old2 in SRC
    msp2, mowner2 = await fresh_contract(SRC.replace(old2, "raise RuntimeError('simulated failure before the final write')", 1), work)
    MODE.write_text("promo")
    r = await call(msp2, "evaluate_review", mowner2, "n1", write=True, is_sync=False)
    after = rec(await call(msp2, "get_review", mowner2, "n1"))
    print(f"EXP2 failing evaluate: kind={r.result_kind.name} data={str(r.result_data)[:70]}")
    print(f"EXP2 stored record after the failed tx (apply_changes=True): state={after.get('state')} classification={after.get('classification')!r} assessment_state={after.get('assessment_state')!r} result_hash={after.get('result_hash')!r}")
    out.append(r.result_kind.name != "RETURN" and after.get("state") == "SUBMITTED" and after.get("classification") == "")
    print("\nEXP1 expected: validator error => disagreement.  EXP2 expected: failed tx leaves NO partial state.")
    print("RESULT", "ALL AS EXPECTED" if all(out) else f"UNEXPECTED {out}")

asyncio.run(main())
