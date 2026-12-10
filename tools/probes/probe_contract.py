# v0.4.0
# { "Depends": "py-genlayer:kzybg95x1gn21dw72m7hyg0maaap04n4nx55j9yt6fkdqxtz6bz0" }

import hashlib
import json

import genlayer as gl
from genlayer.types import *


class Probe(gl.contract.Contract):
    digest: str
    out: str

    def __init__(self):
        pass

    @gl.public.write
    def commit(self, text: str) -> None:
        self.digest = hashlib.sha256(text.encode("utf-8")).hexdigest()

    @gl.public.view
    def get_digest(self) -> str:
        return self.digest

    @gl.public.view
    def get_out(self) -> str:
        return self.out

    @gl.public.write
    def ask_json(self, prompt: str) -> None:
        def leader_fn() -> dict:
            try:
                v = gl.nondet.exec_prompt(prompt, response_format="json")
                return {"ok": json.dumps(v, sort_keys=True)}
            except gl.nondet.NondetException:
                return {"err": "NondetException"}

        def validator_fn(leaders: gl.vm.Result) -> bool:
            return isinstance(leaders, gl.vm.Return) and isinstance(leaders.calldata, dict)

        res = gl.vm.run_nondet_default(leader_fn, validator_fn)
        self.out = json.dumps(res, sort_keys=True)
