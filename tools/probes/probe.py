import asyncio, os, pickle, sys, tempfile, json, hashlib
from pathlib import Path
sys.path.insert(0, "/home/claude/reviewguard/tools/real_engine")
import gvm_harness as h
from origin import calldata as gc
from origin.calldata import Address
A = Address("0x" + "11" * 20)
MODE = Path(os.environ["GVM_CFG"]) / "llm_mode.txt"
def cd(method, *args): return gc.encode({"": method, "args": list(args)})
async def call(sp, method, *args, write=False, is_sync=True):
    return await h._execute(sp, code=None, calldata=cd(method, *args), sender=A, apply_changes=write, is_sync=is_sync)
def show(label, r):
    print(f"[{label}] kind={r.result_kind.name} data={str(r.result_data)[:160]!r}")
    if r.result_kind.name != "RETURN": print("   stderr:", (r.stderr or "")[-600:], "| vm_error:", r.vm_error_description)
async def main():
    code = Path(sys.argv[1]).read_bytes()
    dep, sch = await h.deploy_then_call(code)
    show("deploy", dep); show("schema", sch) if sch else None
    work = Path(tempfile.mkdtemp()); base = work / "b.pickle"; base.write_bytes(pickle.dumps(h.MockStorage()))
    r = await h._execute(base, code=code, calldata=gc.encode({}), sender=A); show("init", r)
    text = "Reseña ñ 😀 é línea\nnueva"
    r = await call(base, "commit", text, write=True); show("commit(sha256)", r)
    v = await call(base, "get_digest"); show("get_digest", v)
    exp = hashlib.sha256(text.encode("utf-8")).hexdigest()
    print("   expected :", exp); print("   in-engine:", v.result_data)
    print("   SHA256 MATCH:", v.result_data == exp)
    for mode in ("yes", "garbage", "fenced"):
        MODE.write_text(mode); r = await call(base, "ask_json", "hello", write=True, is_sync=False); show(f"ask_json mode={mode}", r)
        v = await call(base, "get_out"); print("   out:", str(v.result_data)[:200])
asyncio.run(main())
