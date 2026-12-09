"""Optional local or OpenRouter-backed answering for pricing_chat.

Two roles: classify an unmatched question into an existing deterministic
intent, or answer freeform using only tool/query results as context. The
network is only used when the caller explicitly enables a backend.
"""
import json
import re
from datetime import date
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from config import LOCAL_LLM_BASE_URL as DEFAULT_LOCAL_URL, OPENROUTER_MODEL as DEFAULT_MODEL

OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"

INTENTS = ("bid_screen", "screen", "comps", "resales", "token_sales", "graph", "freeform")


def _credential(name):
    """Resolve an API key via swarm_auth only. Raw environment reads are not allowed (P18)."""
    try:
        from swarm_auth import get_credential
        return get_credential(name) or None
    except Exception:
        return None


def openrouter_key():
    """Return the OpenRouter key via swarm_auth, else None."""
    return _credential("OPENROUTER_API_KEY")


def local_llm_key():
    """Return the local endpoint key via swarm_auth, else None (acamar needs none)."""
    return _credential("LOCAL_LLM_API_KEY")


def post_json(url, payload, key):
    body = json.dumps(payload).encode()
    headers = {
        "Content-Type": "application/json",
        "Accept": "application/json",
        "User-Agent": "BAYC-Pricing-Toolkit/1.0",
    }
    if key:
        headers["Authorization"] = f"Bearer {key}"
    request = Request(url, data=body, headers=headers, method="POST")
    with urlopen(request, timeout=60) as response:
        return json.load(response)


def local_transport(base_url, post=post_json):
    """Adapt the common chat transport to a local OpenAI-compatible endpoint."""
    parsed = urlsplit(base_url)
    if (parsed.scheme not in {"http", "https"} or not parsed.hostname or parsed.username
            or parsed.password or parsed.query or parsed.fragment):
        raise ValueError("LOCAL_LLM_BASE_URL must be an HTTP(S) base URL without credentials")
    endpoint = base_url.rstrip("/") + "/chat/completions"

    def send(_cloud_url, payload, key):
        return post(endpoint, {**payload, "max_tokens": MAX_TOKENS}, key)

    return send


MAX_TOKENS = 512          # acamar listener standard of service cap (local arm only)
OPENROUTER_MAX_TOKENS = 4096  # reasoning models exhaust 512 before emitting content


def chat(messages, *, key, model, post=post_json, max_tokens=OPENROUTER_MAX_TOKENS):
    payload = {"model": model, "messages": messages, "max_tokens": max_tokens}
    result = post(OPENROUTER_URL, payload, key)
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
    suffix = f" through {cutoff}" if cutoff else ""
    if intent == "bid_screen" and token:
        return f"What's my max bid on #{token} at {days} days?{suffix}"
    if intent == "screen":
        return f"Which apes are worth bidding on at {days} days?{suffix}"
    if intent == "comps" and trait:
        return f"Show me {trait} comps" + suffix
    if intent == "resales":
        if token:
            return f"Did #{token} resell within seven days of a batch?{suffix}"
        return (f"resales {trait}" if trait else "batch resales") + suffix
    if intent == "graph" and token:
        return f"graph for #{token}{suffix}"
    if intent == "token_sales" and token:
        return f"#{token}{suffix}"
    return None


FREEFORM_SYSTEM = """You are a BAYC pricing assistant. Answer using ONLY the numbers in CONTEXT.
Never invent prices, offers, sales, or dates. If the context lacks the answer, say so in one sentence.
Keep the reply under five short lines. Include ETH units. Do not give financial advice."""


def context_for(question, db, report, slots):
    """Compact, grounded context: market tail, watchlist rows, and slot-driven query results."""
    from pricing_graph import batch_resales, token_sales, trait_comps

    as_of = report["as_of"]
    cutoff = min(date.fromisoformat(slots["cutoff"]).isoformat(), as_of) if slots.get("cutoff") else as_of
    ctx = {
        "as_of": as_of,
        "sales_through": cutoff,
        "recent_market": [
            {k: d[k] for k in ("date", "floor", "median", "volume", "sale_count")}
            for d in [row for row in report["market"] if row["date"] <= cutoff][-5:]
        ],
        "watchlist": [
            {k: r[k] for k in ("token", "value", "ask", "low", "high", "test_listing", "classification")}
            for r in report["t4"] if cutoff == as_of
        ],
    }
    if slots.get("trait"):
        ctx["trait_comps"] = [dict(row) for row in trait_comps(db, slots["trait"], cutoff, 8, slots.get("token"))]
    if slots.get("token"):
        ctx["token_sales"] = [dict(row) for row in token_sales(db, slots["token"], cutoff, 5)]
    if any(w in question.casefold() for w in ("batch", "resell", "resold", "flip")):
        ctx["batch_resales"] = [dict(row) for row in batch_resales(db, cutoff, slots.get("trait"), slots.get("token"), 5)]
    return ctx


def freeform(question, db, report, slots, *, key, model, post=post_json):
    ctx = context_for(question, db, report, slots)
    messages = [
        {"role": "system", "content": FREEFORM_SYSTEM},
        {"role": "user", "content": f"CONTEXT = {json.dumps(ctx)}\nQUESTION = {question}"},
    ]
    return chat(messages, key=key, model=model, post=post)


def llm_reply(question, db, report, traits, responder, *, key, model, post=post_json):
    """Hybrid fallback: classify to a known intent, else grounded freeform. None on failure."""
    try:
        slots = classify(question, traits, key=key, model=model, post=post)
        # Preserve an explicit calendar cutoff even if the model omits it.
        cutoff = re.search(r"\b\d{4}-\d{2}-\d{2}\b", question)
        if cutoff:
            slots["cutoff"] = date.fromisoformat(cutoff[0]).isoformat()
        phrase = canonical(slots)
        if phrase is not None:
            return responder(phrase)
        return freeform(question, db, report, slots, key=key, model=model, post=post)
    except Exception:
        return None
