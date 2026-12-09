"""Run the graph/OpenRouter and local/OpenRouter BAYC comparisons."""
import argparse
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from time import monotonic
from types import SimpleNamespace

from bayc import analyze
from developer_config import load_settings
from llm_chat import (DEFAULT_LOCAL_URL, DEFAULT_MODEL, llm_reply, local_llm_key,
                      local_transport, openrouter_key, post_json)
from pricing_chat import answer
from pricing_graph import connect

CASES = (
    ("bid-60", "For token 4113, what's the most I should pay with a two-month holding period?",
     "What's my max bid on #4113 at 60 days?",
     ("5.10 WETH", "5.49 WETH"), ()),
    ("diamond-cutoff", "Which completed trades support Diamond Stud valuation through 2026-12-02?",
     "Show me Diamond Stud comps through 2026-12-02",
     ("2026-12-02", "#5149", "9.500 ETH"), ("#3111",)),
    ("batch-resale", "Trace whether token 6452 changed hands again after its bulk purchase.",
     "Did #6452 resell within seven days of a batch?",
     ("5.730", "6.450 ETH"), ()),
    ("graph-cutoff", "Sketch the lineage of collectible 6452 through 2026-12-02.",
     "Show graph for #6452 through 2026-12-02",
     ("#6452",), ("5.730 ETH", "6.450 ETH")),
)


def diagnostics(text, expected, excluded):
    if text is None:
        return {"status": "no_answer", "missing": list(expected), "forbidden": []}
    missing = [value for value in expected if value not in text]
    forbidden = [value for value in excluded if value in text]
    return {"status": "needs_review" if missing or forbidden else "checks_passed",
            "missing": missing, "forbidden": forbidden}


def measure(question, db, report, traits, responder, *, model, key, post):
    calls = []

    def trace(url, payload, secret):
        # Hash only the messages, so the same prompt hashes match across model aliases.
        digest = sha256(json.dumps(payload["messages"], sort_keys=True).encode()).hexdigest()
        record = {"prompt_sha256": digest}
        calls.append(record)
        started = monotonic()
        try:
            result = post(url, payload, secret)
            record["reported_model"] = result.get("model")
            if isinstance(result.get("usage"), dict):
                record["usage"] = {k: v for k, v in result["usage"].items()
                                   if k in {"prompt_tokens", "completion_tokens", "total_tokens", "cost"}
                                   and isinstance(v, (int, float))}
            return result
        except Exception as exc:
            record["error_type"] = type(exc).__name__
            raise
        finally:
            record["elapsed_ms"] = round((monotonic() - started) * 1000)

    text = llm_reply(question, db, report, traits, responder, key=key, model=model, post=trace)
    return {"answer": text, "calls": calls}


def run(args, snapshot, watchlist):
    model = SimpleNamespace(fee=.02, gas=.01, hurdle=.05, rare_count=250, downside=-.10,
                            upside=.10, monthly=[-.10, 0, .10], fx_token="4113", entry=None, exit=None)
    report = analyze(snapshot, watchlist, model)
    db = connect(snapshot)
    try:
        traits = [row[0] for row in db.execute("SELECT DISTINCT label FROM supply ORDER BY label")]

        def responder(phrase):
            return answer(phrase, db, report)

        arms = {}
        if not args.baseline_only:
            arms["openrouter"] = {"model": args.openrouter_model, "key": args.openrouter_key,
                                  "post": post_json}
        if args.exp == "exp-bayc-2":
            arms["local"] = {"model": args.local_model, "key": local_llm_key(),
                             "post": local_transport(args.local_url)}
        rows = []
        for case, question, canonical, expected, excluded in CASES:
            baseline = {"answer": responder(canonical)}
            baseline.update(diagnostics(baseline["answer"], expected, excluded))
            results = {}
            for name, backend in arms.items():
                result = measure(question, db, report, traits, responder, **backend)
                result.update(diagnostics(result["answer"], expected, excluded))
                result["exact_graph_match"] = result["answer"] == baseline["answer"]
                results[name] = result
            if args.exp == "exp-bayc-2":
                external, internal = results["openrouter"], results["local"]
                a = [call["prompt_sha256"] for call in external["calls"]]
                b = [call["prompt_sha256"] for call in internal["calls"]]
                comparison = {"first_prompt_match": bool(a and b and a[0] == b[0]),
                              "all_prompt_hashes_match": bool(a and b and a == b),
                              "exact_answer_match": (external["answer"] == internal["answer"]
                                                     if external["answer"] is not None
                                                     and internal["answer"] is not None else None)}
            else:
                comparison = None
            rows.append({"case": case, "prompt": question, "graph_query": canonical,
                         "graph": baseline, "models": results, "paired": comparison})
    finally:
        db.close()
    return {"experiment": args.exp, "as_of": snapshot["as_of"],
            "run_at": datetime.now(timezone.utc).isoformat(),
            "baseline_only": args.baseline_only,
            "model_ids": {name: backend["model"] for name, backend in arms.items()},
            "cases": rows}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("exp", choices=("exp-bayc-1", "exp-bayc-2"))
    parser.add_argument("--snapshot", type=Path, default=Path("dec08_snapshot.json"))
    parser.add_argument("--watchlist", type=Path, default=Path("watchlist.json"))
    parser.add_argument("--openrouter-model", help="override the configured OpenRouter model")
    parser.add_argument("--local-model", help="override the configured local model")
    parser.add_argument("--local-url", help="override the configured local server")
    parser.add_argument("--baseline-only", action="store_true")
    parser.add_argument("--out", type=Path)
    parser.add_argument("--env-file", type=Path, help="non-secret model settings (default: .env)")
    args = parser.parse_args()
    try:
        settings = load_settings(args.env_file)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    args.openrouter_model = args.openrouter_model or settings.get("OPENROUTER_MODEL", DEFAULT_MODEL)
    args.local_model = args.local_model or settings.get("LOCAL_MODEL")
    args.local_url = args.local_url or settings.get("LOCAL_LLM_BASE_URL", DEFAULT_LOCAL_URL)
    if args.exp == "exp-bayc-2" and (args.baseline_only or not args.local_model):
        parser.error("exp-bayc-2 requires a local model ID for the paired run")
    args.openrouter_key = None if args.baseline_only else openrouter_key()
    if not args.baseline_only and not args.openrouter_key:
        parser.error("An OpenRouter key is required for a live comparison")
    try:
        snapshot_bytes = args.snapshot.read_bytes()
        watchlist_bytes = args.watchlist.read_bytes()
        result = run(args, json.loads(snapshot_bytes), json.loads(watchlist_bytes))
    except (OSError, ValueError, KeyError) as exc:
        parser.error(str(exc))
    result["snapshot_sha256"] = sha256(snapshot_bytes).hexdigest()
    result["watchlist_sha256"] = sha256(watchlist_bytes).hexdigest()
    output = args.out or Path("output/experiments") / (
        f"{args.exp}-{datetime.now(timezone.utc):%Y%m%dT%H%M%S%fZ}.json"
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with output.open("x", encoding="utf-8") as handle:
        json.dump(result, handle, indent=2, allow_nan=False)
        handle.write("\n")
    print(output)


if __name__ == "__main__":
    main()
