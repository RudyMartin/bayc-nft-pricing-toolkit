"""Local BAYC pricing assistant for common pricing, bid and resale questions."""
import argparse
import json
import re
from datetime import date
from pathlib import Path
from math import floor
from types import SimpleNamespace

from bayc import analyze
from live_data import archive, opensea_key, refresh
from config import load_settings
from llm_chat import (DEFAULT_LOCAL_URL, DEFAULT_MODEL, llm_reply, local_llm_key,
                      local_transport, openrouter_key, post_json)
from pricing_graph import batch_resales, connect, render_token, token_sales, trait_comps

HELP = """Try:
  Is #4113 overpriced?
  What's my max bid on #4113 at 60 days?
  Show me Diamond Stud comps through 2026-12-03
  Did #6452 resell within seven days of a batch?
  Show graph for #6452
  Which apes are worth bidding on at 30 days?
Include # before a token ID. Use YYYY-MM-DD for a historical cutoff.
Commands: /refresh, /static, /status, exit."""


def market_link(token):
    return f"https://opensea.io/item/ethereum/0xbc4ca0eda7647a8ab7c2061c2e118a18a936f13d/{token}"


def money(n):
    return f"{n:.2f}" if n is not None else "unavailable"


def bid_money(n):
    return money(floor(n * 100) / 100) if n is not None else "unavailable"


def answer(question, db, report):
    q=question.casefold()
    match=re.search(r"#(\d{1,5})\b",q)
    token=match[1] if match else None
    cutoff=re.search(r"\b\d{4}-\d{2}-\d{2}\b",q)
    as_of=report["as_of"]
    try:
        through=min(as_of,date.fromisoformat(cutoff[0]).isoformat()) if cutoff else as_of
    except ValueError:
        return "Use a valid date in YYYY-MM-DD format."
    horizon=re.search(r"\b(30|60|90|180)\s*[- ]?\s*days?\b",q)
    days=int(horizon[1]) if horizon else 30
    label=next((r[0] for r in db.execute("SELECT DISTINCT label FROM supply ORDER BY length(label) DESC,label")
                if len(r[0])>=4 and re.search(r"(?<!\w)"+re.escape(r[0].casefold())+r"(?!\w)",q)),None)
    watched={r["token"]:r for r in report["t4"]}
    item=watched.get(token)
    if "graph" in q and token:
        try:
            return "\n".join((f"Sales through {through} UTC. Traits from the snapshot.", "```mermaid",
                              render_token(db,token,through),"```"))
        except ValueError as exc:
            return str(exc)
    if "batch" in q or "resell" in q or "resold" in q or "resales" in q:
        results=batch_resales(db,through,label,token,5)
        lines=[f"Observed buyer-wallet resales within seven days, through {through} UTC."]
        for r in results:
            fx=(f" Approx. USD: ${r['approx_entry_usd']:,.0f} → ${r['approx_exit_usd']:,.0f}."
                if r["approx_entry_usd"] is not None and r["approx_exit_usd"] is not None else "")
            lines.append(f"- #{r['token']}: {r['entry']:.3f} → {r['exit']:.3f} ETH in {r['hold_days']:g} days.{fx} https://etherscan.io/tx/{r['exit_tx']}")
        return "\n".join(lines+["USD uses the previous UTC close as a proxy, before fees."] if results
                         else lines+["No matching resale was observed in the snapshot."])
    if "comp" in q or (label and not token):
        if not label and item:
            label=item["value"]
        if not label:
            return "Name the trait you want to compare, such as Diamond Stud."
        results=trait_comps(db,label,through,8,token)
        lines=[f"{label} comps through {through} UTC. Latest qualifying sale per comparable ape."]
        lines += [f"- #{r['token']} · {r['day']} · {r['eth']:.3f} ETH · https://etherscan.io/tx/{r['tx']}" for r in results]
        return "\n".join(lines if results else lines+["No comparable sales were observed."])
    if "bid" in q or item:
        if through!=as_of:
            return f"Valuations and bids use the {as_of} watchlist. Ask for historical comps or batch resales through {through}."
        def cap(r):
            return next(c for c in r["holding_screen"]["bid_caps"] if c["days"]==days)
        if item:
            screen=item["holding_screen"]
            c=cap(item)
            return (f"#{token} · {item['value']} · {as_of} snapshot\n"
                    f"Observed ask: {money(item['ask'])} ETH. Observed best offer: {money(screen['best_offer'])} WETH.\n"
                    f"Fair value: {money(item['low'])}–{money(item['high'])} ETH. Test listing: {money(item['test_listing'])} ETH.\n"
                    f"{days}-day downside max bid: {bid_money(c['low_comp'])} WETH at the low comp, "
                    f"{bid_money(c['test_listing'])} WETH at the test listing.\n"
                    f"{market_link(token)}\n"
                    "Assumes −10% ETH/USD per 30 days, 2% exit fees, 0.01 ETH gas and a 5% annual USD hurdle.")
        if not token:
            eligible=[r for r in watched.values() if cap(r)["low_comp_clears_best_offer"] is True]
            lines=[f"{days}-day downside screen using offers verified in the {as_of} snapshot."]
            for r in sorted(eligible,key=lambda a:cap(a)["low_comp"]-a["holding_screen"]["best_offer"],reverse=True):
                lines.append(f"- #{r['token']} · {r['value']}: {bid_money(cap(r)['low_comp'])} WETH ceiling vs. "
                             f"{money(r['holding_screen']['best_offer'])} WETH best offer. {market_link(r['token'])}")
            if not eligible:
                lines.append("No verified offer was below the low-comp cap.")
            return "\n".join(lines+["Apes with missing offers are excluded. Offers and seller acceptance can change."])
    if token:
        sales=token_sales(db,token,through,5)
        return "\n".join([f"#{token} completed sales through {through} UTC:"]+
            ([f"- {r['day']} · {r['eth']:.3f} ETH · https://etherscan.io/tx/{r['tx']}" for r in sales]
             if sales else ["No qualifying sales were observed."]))
    return HELP


def data_status(snapshot, *, replay=False):
    info = snapshot.get("refresh")
    if not info:
        return f"Data: Static · {snapshot['as_of']} UTC"
    sources = info["sources"]
    base = info["baseline_date"]
    mode = "Replay" if replay else "Refresh"
    lines = [f"Data: {mode} · captured {info['observed_at']}"]
    for key, label in (("fx", "ETH/USD"), ("floor", "Floor"), ("listings", "Listings"), ("sales", "Sales")):
        source = sources[key]
        detail = source["detail"]
        lines.append(f"{label}: {source['status']} ({detail})"
                     if source["status"] == "refreshed" else
                     f"{label}: {base} baseline ({detail})")
    offers = [v for k,v in sources.items() if k.startswith("offer:")]
    count = sum(v["status"] == "refreshed" for v in offers)
    lines.append(f"Best offers: {count}/{len(offers)} item queries refreshed; unavailable offers are excluded.")
    lines.append(f"Trait metadata and reviewed pricing overrides remain dated {base}.")
    return "\n".join(lines)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("watchlist",type=Path,nargs="?")
    p.add_argument("--mode",choices=("static","refresh"),default="static")
    p.add_argument("--archive-dir",type=Path,default=Path("output/snapshots"))
    llm = p.add_mutually_exclusive_group()
    llm.add_argument("--llm", action="store_true", help="route unmatched questions through OpenRouter")
    llm.add_argument("--local-llm", action="store_true", help="use a local OpenAI-compatible model")
    p.add_argument("--openrouter-model", help="override OPENROUTER_MODEL with --llm")
    p.add_argument("--local-model", help="override LOCAL_MODEL with --local-llm")
    p.add_argument("--env-file", type=Path, help="optional non-secret model settings file")
    p.add_argument("--ask")
    args=p.parse_args()
    try:
        settings = load_settings(args.env_file)
    except (ValueError, OSError) as exc:
        p.error(str(exc))
    if args.openrouter_model and not args.llm or args.local_model and not args.local_llm:
        p.error("Use --openrouter-model with --llm and --local-model with --local-llm.")
    base=json.loads(args.snapshot.read_text(encoding="utf-8"))
    if "snapshot" in base and "watchlist" in base:
        if args.watchlist is not None or args.mode == "refresh":
            p.error("Replay archives by themselves. Use the original snapshot and watchlist to refresh.")
        base, config = base["snapshot"], base["watchlist"]
        replay = True
    else:
        if args.watchlist is None:
            p.error("Supply a watchlist with a plain snapshot.")
        config=json.loads(args.watchlist.read_text(encoding="utf-8"))
        replay = False
    model=SimpleNamespace(fee=.02,gas=.01,hurdle=.05,rare_count=250,downside=-.10,upside=.10,
                          monthly=[-.10,0,.10],fx_token="4113",entry=None,exit=None)
    llm_key = None
    llm_model = None
    llm_post = post_json
    if args.local_llm:
        llm_model = args.local_model or settings.get("LOCAL_MODEL")
        if not llm_model:
            p.error("--local-llm requires --local-model or a configured LOCAL_MODEL to match the server's model name")
        try:
            llm_post = local_transport(settings.get("LOCAL_LLM_BASE_URL", DEFAULT_LOCAL_URL))
        except ValueError as exc:
            p.error(str(exc))
        llm_key = local_llm_key()
    elif args.llm:
        llm_key = openrouter_key()
        if llm_key:
            llm_model = args.openrouter_model or settings.get("OPENROUTER_MODEL") or DEFAULT_MODEL
        else:
            print("OPENROUTER_API_KEY not found; running without the LLM.")
    db = None

    def load_state(mode):
        nonlocal db, report, banner
        if replay and mode == "refresh":
            print("Refresh requires the original snapshot and watchlist. Replay remains active.")
            return
        snapshot, current = base, config
        if mode == "refresh":
            snapshot, current = refresh(base, config, key=opensea_key())
        try:
            new_report = analyze(snapshot,current,model)
            new_db = connect(snapshot)
        except (KeyError, ValueError, TypeError) as exc:
            raise SystemExit(f"Invalid pricing snapshot: {exc}") from exc
        if mode == "refresh":
            print(f"Saved refresh snapshot: {archive(args.archive_dir, snapshot, current)}")
        if db is not None:
            db.close()
        db, report = new_db, new_report
        banner = data_status(snapshot, replay=replay)
        if llm_model:
            banner += f" · LLM {llm_model}"

    def reply(question):
        if re.search(r"\b\d{4}-\d{2}-\d{2}T\d{2}:\d{2}", question) or (
            "valid-at" in question.casefold() or "known-at" in question.casefold()
        ):
            return "For event-time and knowledge-time cutoffs, use pricing_graph.py with --valid-at and --known-at."
        result = answer(question, db, report)
        if result == HELP and llm_model:
            traits = [r[0] for r in db.execute("SELECT DISTINCT label FROM supply")]
            routed = llm_reply(question, db, report, traits,
                               lambda phrase: answer(phrase, db, report),
                               key=llm_key, model=llm_model, post=llm_post)
            if routed:
                result = routed
        if banner.startswith("Data: Static"):
            return result
        return f"{banner}\n\n{result}"

    report, banner = None, ""
    load_state(args.mode)
    try:
        if args.ask:
            print(reply(args.ask))
            return
        print(banner)
        print(HELP)
        while True:
            try:
                question=input("\nBAYC> ").strip()
            except (EOFError,KeyboardInterrupt):
                print()
                break
            command = question.casefold()
            if command in {"quit","exit"}:
                break
            if command in {"/static", "/refresh", "/status"}:
                if command != "/status":
                    load_state(command[1:])
                print(banner)
            elif question:
                print(reply(question))
    finally:
        if db is not None:
            db.close()


if __name__=="__main__":
    main()
