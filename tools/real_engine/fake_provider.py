"""Fake OpenAI-compatible provider for the REAL llm module. Its reply is the text mapped to the mode in $GVM_CFG/llm_mode.txt
(edit REPLIES for your contract; the tests switch mode between leader and validator runs to script disagreement)."""
import os
from pathlib import Path
from aiohttp import web

MODE = Path(os.environ.get("GVM_CFG", ".")) / "llm_mode.txt"
import json
PROMO = "https://shop.example/deal now for 50% off"
SPAM = "Buy now buy now buy now"
UNI = "Visit https://shop.example/deal for 50% off"
def _r(state, *pairs):
    return json.dumps({"assessment_state": state, "findings": [{"reason_code": c, "quote": q} for c, q in pairs]})
REPLIES = {
    "promo": _r("ASSESSABLE", ("PROMOTIONAL_CONTENT", PROMO)),
    "promo_fenced": "```json\n" + _r("ASSESSABLE", ("PROMOTIONAL_CONTENT", PROMO)) + "\n```",
    "promo_spam": _r("ASSESSABLE", ("SPAM_LIKE_CONTENT", SPAM), ("PROMOTIONAL_CONTENT", PROMO)),
    "spam_promo": _r("ASSESSABLE", ("PROMOTIONAL_CONTENT", PROMO), ("SPAM_LIKE_CONTENT", SPAM)),
    "spam_only": _r("ASSESSABLE", ("SPAM_LIKE_CONTENT", SPAM)),
    "clean": _r("ASSESSABLE"),
    "insufficient": _r("INSUFFICIENT"),
    "unicode_promo": _r("ASSESSABLE", ("PROMOTIONAL_CONTENT", UNI)),
    "garbage": "I cannot comply",
    "empty": "",
    "quote_missing": _r("ASSESSABLE", ("PROMOTIONAL_CONTENT", "a quote that is not in the review")),
    "bad_code": _r("ASSESSABLE", ("APPROVED", PROMO)),
    "extra_keys": json.dumps({"assessment_state": "ASSESSABLE", "findings": [], "classification": "NO_CLEAR_SIGNAL"}),
    "chatty": "Sure! Here is the result: " + _r("ASSESSABLE"),
    "insufficient_with_findings": _r("INSUFFICIENT", ("PROMOTIONAL_CONTENT", PROMO)),
}


async def chat(request):
    body = await request.json()
    (MODE.parent / 'last_request.json').write_text(json.dumps(body))
    content = REPLIES.get(MODE.read_text().strip() if MODE.exists() else "garbage", REPLIES["garbage"])   # unknown mode => unusable output
    return web.json_response({"id": "x", "object": "chat.completion", "created": 0, "model": "gpt-4o",
        "choices": [{"index": 0, "message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}})

app = web.Application(); app.router.add_post("/{tail:.*}", chat)
web.run_app(app, host="127.0.0.1", port=8099, print=None)
