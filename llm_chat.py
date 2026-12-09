"""Optional OpenRouter-backed answering for pricing_chat.

Two roles: classify an unmatched question into an existing deterministic
intent, or answer freeform using only tool/query results as context. The
network is never touched unless --llm is passed and a key resolves.
"""
import json
import os
from urllib.request import Request, urlopen

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "deepseek/deepseek-v4-pro"

INTENTS = ("bid_screen", "screen", "comps", "resales", "token_sales", "graph", "freeform")


def openrouter_key():
    """Return the OpenRouter key from swarm_auth or the environment."""
    try:
        from swarm_auth import get_credential

        key = get_credential("OPENROUTER_API_KEY")
    except Exception:
        key = None
    return key or os.environ.get("OPENROUTER_API_KEY") or None


def post_json(url, payload, key):
    body = json.dumps(payload).encode()
    request = Request(
        url,
        data=body,
        headers={
            "Authorization": f"Bearer {key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
            "User-Agent": "BAYC-Pricing-Toolkit/1.0",
        },
        method="POST",
    )
    with urlopen(request, timeout=30) as response:
        return json.load(response)


def chat(messages, *, key, model, post=post_json):
    result = post(OPENROUTER_URL, {"model": model, "messages": messages}, key)
    return result["choices"][0]["message"]["content"]


CLASSIFY_SYSTEM = """You convert BAYC NFT pricing questions into JSON. Reply with ONLY a JSON object, no prose.

Schema: {"intent": one of INTENTS, "token": numeric string or null, "trait": exact trait label or null,
"cutoff": "YYYY-MM-DD" or null, "days": one of 30,60,90,180}

INTENTS:
- bid_screen: max bid / fair value / overpriced for a specific watched ape
- screen: which apes are worth bidding on (no specific token)
- comps: comparable sales for a trait
- resales: batch flips, resales within days of a batch purchase
- token_sales: sale history for one token that is not about bidding
- graph: mermaid transaction graph for one token
- freeform: anything else

Default days is 30. Trait must be one of TRAITS or null."""


def classify(question, traits, *, key, model, post=post_json):
    """Map a question to a deterministic intent. Returns a slot dict or {"intent": "freeform"}."""
    messages = [
        {"role": "system", "content": CLASSIFY_SYSTEM.replace("INTENTS", str(list(INTENTS)))},
        {"role": "user", "content": f"TRAITS = {json.dumps(sorted(traits))}\nQUESTION = {question}"},
    ]
    raw = chat(messages, key=key, model=model, post=post)
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("```")[1].lstrip("json").strip()
    slots = json.loads(text)
    if slots.get("intent") not in INTENTS:
        return {"intent": "freeform"}
    days = slots.get("days")
    if days not in (30, 60, 90, 180):
        slots["days"] = 30
    return slots


def canonical(slots):
    """Rebuild a classified question in the phrasing the rule matcher already handles."""
    intent, token, trait = slots.get("intent"), slots.get("token"), slots.get("trait")
    cutoff, days = slots.get("cutoff"), slots.get("days") or 30
    if intent == "bid_screen" and token:
        return f"What's my max bid on #{token} at {days} days?"
    if intent == "screen":
        return f"Which apes are worth bidding on at {days} days?"
    if intent == "comps" and trait:
        return f"Show me {trait} comps" + (f" through {cutoff}" if cutoff else "")
    if intent == "resales":
        if token:
            return f"Did #{token} resell within seven days of a batch?"
        return f"resales {trait}" if trait else "batch resales"
    if intent == "graph" and token:
        return f"graph for #{token}"
    if intent == "token_sales" and token:
        return f"#{token}"
    return None


FREEFORM_SYSTEM = """You are a BAYC pricing assistant. Answer using ONLY the numbers in CONTEXT.
Never invent prices, offers, sales, or dates. If the context lacks the answer, say so in one sentence.
Keep the reply under five short lines. Include ETH units. Do not give financial advice."""


def context_for(question, db, report, slots):
    """Compact, grounded context: market tail, watchlist rows, and slot-driven query results."""
    from pricing_graph import batch_resales, token_sales, trait_comps

    as_of = report["as_of"]
    cutoff = slots.get("cutoff") or as_of
    ctx = {
        "as_of": as_of,
        "recent_market": [
            {k: d[k] for k in ("date", "floor", "median", "volume", "sale_count")}
            for d in report["market"][-5:]
        ],
        "watchlist": [
            {k: r[k] for k in ("token", "value", "ask", "low", "high", "test_listing", "classification")}
            for r in report["t4"]
        ],
    }
    if slots.get("trait"):
        ctx["trait_comps"] = trait_comps(db, slots["trait"], cutoff, 8, slots.get("token"))
    if slots.get("token"):
        ctx["token_sales"] = token_sales(db, slots["token"], cutoff, 5)
    if any(w in question.casefold() for w in ("batch", "resell", "resold", "flip")):
        ctx["batch_resales"] = batch_resales(db, cutoff, slots.get("trait"), slots.get("token"), 5)
    return ctx


def freeform(question, db, report, slots, *, key, model, post=post_json):
    ctx = context_for(question, db, report, slots)
    messages = [
        {"role": "system", "content": FREEFORM_SYSTEM},
        {"role": "user", "content": f"CONTEXT = {json.dumps(ctx, default=str)}\nQUESTION = {question}"},
    ]
    return chat(messages, key=key, model=model, post=post)


def llm_reply(question, db, report, traits, responder, *, key, model, post=post_json):
    """Hybrid fallback: classify to a known intent, else grounded freeform. None on failure."""
    try:
        slots = classify(question, traits, key=key, model=model, post=post)
        phrase = canonical(slots)
        if phrase is not None:
            return responder(phrase)
        return freeform(question, db, report, slots, key=key, model=model, post=post)
    except Exception:
        return None
