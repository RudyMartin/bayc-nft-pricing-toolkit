"""Local BAYC pricing assistant for common pricing, bid and resale questions."""
import argparse
import json
import re
from datetime import date
from pathlib import Path
from math import floor
from types import SimpleNamespace

from bayc import analyze
from pricing_graph import batch_resales, connect, render_token, token_sales, trait_comps

HELP = """Try:
  Is #4113 overpriced?
  What's my max bid on #4113 at 60 days?
  Show me Diamond Stud comps through 2026-12-03
  Did #6452 resell within seven days of a batch?
  Show graph for #6452
  Which apes are worth bidding on at 30 days?
Include # before a token ID. Use YYYY-MM-DD for a historical cutoff."""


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
            lines=[f"{days}-day downside screen using {as_of} observed offers."]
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


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("snapshot",type=Path)
    p.add_argument("watchlist",type=Path)
    p.add_argument("--ask")
    args=p.parse_args()
    snapshot=json.loads(args.snapshot.read_text())
    config=json.loads(args.watchlist.read_text())
    model=SimpleNamespace(fee=.02,gas=.01,hurdle=.05,rare_count=250,downside=-.10,upside=.10,
                          monthly=[-.10,0,.10],fx_token="4113",entry=None,exit=None)
    report=analyze(snapshot,config,model)
    db=connect(snapshot)
    if args.ask:
        print(answer(args.ask,db,report))
        return
    print(HELP)
    while True:
        try:
            question=input("\nBAYC> ").strip()
        except (EOFError,KeyboardInterrupt):
            print()
            break
        if question.casefold() in {"quit","exit"}:
            break
        if question:
            print(answer(question,db,report))


if __name__=="__main__":
    main()
