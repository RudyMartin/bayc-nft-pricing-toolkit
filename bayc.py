"""BAYC market, comp and holding-period calculations from a dated snapshot."""
import argparse
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta, timezone
import json
from pathlib import Path
from statistics import median, quantiles
from math import isfinite, log

THEMES = {
    "Nautical": {"Clothes": ["Admirals Coat", "Sailor Shirt", "Navy Striped Tee"],
                 "Hat": ["Fisherman's Hat", "Sea Captain's Hat", "Seaman's Hat", "Trippy Captain's Hat"]},
    "BAYC merch": {"Clothes": ["Bayc T Black", "Bayc T Red", "Sleeveless Logo T"],
                  "Hat": ["Bayc Flipped Brim", "Bayc Hat Black", "Bayc Hat Red"]},
    "Formalwear": {"Clothes": ["Black Suit", "Blue Dress", "Prom Dress", "Smoking Jacket", "Tweed Suit"],
                   "Hat": ["Bowler"]},
    "Western": {"Clothes": ["Cowboy Shirt"], "Hat": ["Cowboy Hat"]},
    "Punk and biker": {"Clothes": ["Biker Vest", "Leather Jacket", "Leather Punk Jacket"],
                       "Hat": ["Faux Hawk", "Short Mohawk", "Police Motorcycle Helmet"]},
    "Sci-fi": {"Clothes": ["Space Suit"], "Eyes": ["Robot", "Cyborg", "Blue Beams", "Laser Eyes", "Holographic"]},
    "Robot Eyes": {"Eyes": ["Robot"]},
    "BAYC-branded hats": {"Hat": ["Bayc Flipped Brim", "Bayc Hat Black", "Bayc Hat Red"]},
    "BAYC red tees": {"Clothes": ["Bayc T Red"]},
}
DAY = 86400


def day(trade):
    return datetime.fromtimestamp(trade["time"], timezone.utc).date()


def stats(values):
    return median(values) if values else None


def latest(trades):
    return list({t["tokenId"]: t for t in trades}.values())


def matches(attrs, theme):
    return any(attrs.get(key) in values for key, values in theme.items())


def groups(rows, key):
    result = defaultdict(list)
    for row in rows:
        result[key(row)].append(row)
    return result


def net_spread(entry, exit_price, fee, gas=0):
    return exit_price * (1 - fee) - entry - gas


def hold_scenarios(entry, exit_price, spot, fee, gas, hurdle, monthly):
    results = []
    for days in (30, 60, 90, 180):
        target = (entry + gas) * spot * (1 + hurdle) ** (days / 365)
        proceeds_eth = exit_price * (1 - fee)
        break_even_fx = target / proceeds_eth
        scenarios = []
        for drift in monthly:
            fx = spot * (1 + drift) ** (days / 30)
            scenarios.append({
                "monthly_eth_return": drift, "eth_usd": fx,
                "usd_pnl": proceeds_eth * fx - (entry + gas) * spot,
                "exit_eth_for_hurdle": target / (fx * (1 - fee)),
            })
        results.append({"days": days, "eth_usd_for_hurdle": break_even_fx, "scenarios": scenarios})
    return results


def max_downside_bid(exit_price, days, fee, gas, hurdle, monthly):
    """Maximum entry in ETH satisfying the USD hurdle after upfront gas."""
    return max(0.0, exit_price * (1 - fee) * (1 + monthly) ** (days / 30)
               / (1 + hurdle) ** (days / 365) - gas)


def bid_screen(row, spec, spot, args):
    entry = row["max_bid"] or row["ask"] or spec.get("historical_entry")
    exit_price = row["test_listing"]
    low = row["low"]
    baseline = ("bid ceiling" if row["max_bid"] is not None else
                "observed ask" if row["ask"] is not None else "historical fill")
    result = {"entry": entry, "entry_basis": baseline if entry is not None else None,
              "best_offer": spec.get("best_offer"), "downside_monthly": args.downside,
              "bid_caps": [], "scenario_pnl": [], "downside_nominal_break_even_days": None}
    for days in (30, 60, 90, 180):
        caps = {
            label: max_downside_bid(price, days, args.fee, args.gas, args.hurdle, args.downside)
            if price is not None else None
            for label, price in (("test_listing", exit_price), ("low_comp", low))
        }
        offer = result["best_offer"]
        caps["low_comp_clears_best_offer"] = (caps["low_comp"] > offer
                                               if offer is not None and caps["low_comp"] is not None else None)
        result["bid_caps"].append({"days": days, **caps})
    if entry is not None and exit_price is not None:
        net = exit_price * (1 - args.fee)
        cost = entry + args.gas
        result["downside_nominal_break_even_days"] = (
            0 if net <= cost else 30 * log(cost / net) / log(1 + args.downside))
        for rate in (args.downside, 0, args.upside):
            result["scenario_pnl"].append([
                (net * (1 + rate) ** (days / 30) - cost) * spot for days in (30, 60, 90, 180)
            ])
    return result


def analyze(data, config, args):
    as_of = date.fromisoformat(data["as_of"])
    anchor = data["current_floor"]
    first = as_of - timedelta(days=89)
    month = as_of - timedelta(days=29)
    split = date.fromisoformat(config["split_date"]) if "split_date" in config else as_of - timedelta(days=7)
    traits, floor = data["traits"], data["floor"]
    trades = sorted({t["tradeId"]: t for t in data["trades"] if first <= day(t) <= as_of}.values(),
                    key=lambda t: t["time"])
    clean = [t for t in trades if t["unitPrice"] > 0 and not t["ohlcExcluded"]]
    by_date = groups(clean, day)
    by_token = groups(clean, lambda t: t["tokenId"])
    baseline = {d: median(t["unitPrice"] for t in ts) for d, ts in by_date.items()}
    listings = [r for r in data["listings"] if r["status"] == "ACTIVE"]
    asks = {}
    for order in sorted(listings, key=lambda r: r["price"]):
        if order["items"] == 1:
            asks.setdefault(order["token"], order)
    asks_by_seller = groups(asks.values(), lambda r: r["seller"])
    market = []
    all_by_date = groups(trades, day)
    for offset in range(30):
        d = month + timedelta(days=offset)
        tape = all_by_date.get(d)
        volume_trades = [t for t in tape or [] if t["unitPrice"] > 0 and not t["volumeExcluded"]]
        prices = [t["unitPrice"] for t in volume_trades]
        sellers = Counter(t["seller"] for t in volume_trades)
        market.append({"date": str(d), "floor": floor.get(str(d)), "sales": prices,
                       "median": stats(prices), "volume": sum(prices) if tape is not None else None,
                       "sale_count": len(prices) if tape is not None else None,
                       "seller_count": len(sellers) if tape is not None else None,
                       "sellers": dict(sellers.most_common()),
                       "transaction_count": len({t["txHash"] for t in volume_trades}),
                       "distinct_apes": len({t["tokenId"] for t in volume_trades}),
                       "accepted_bids": sum(t["tradeType"] == "bid_accept" for t in volume_trades),
                       "partial": d == as_of and data.get("partial_last_day", False)})

    t1 = {}
    for label, theme in config.get("themes", THEMES).items():
        t1[label] = []
        for start, stop in ((month, split - timedelta(days=1)), (split, as_of)):
            subset = latest(t for t in clean if start <= day(t) <= stop
                            and matches(traits.get(t["tokenId"], {}), theme))
            t1[label].append({"from": str(start), "through": str(stop), "n": len(subset),
                              "median": stats([t["unitPrice"] for t in subset]),
                              "premium": stats([t["unitPrice"] / baseline[day(t)] - 1 for t in subset])})

    trait_trades = defaultdict(list)
    for t in clean:
        for attribute in traits.get(t["tokenId"], {}).items():
            trait_trades[attribute].append(t)
    t2 = []
    for key, counts in data["trait_supply"].items():
        for value, supply in counts.items():
            if supply > args.rare_count:
                continue
            subset = latest(trait_trades[(key, value)])
            premiums = [t["unitPrice"] / baseline[day(t)] - 1 for t in subset]
            t2.append({"trait": key, "value": value, "supply": supply, "n": len(subset),
                       "median": stats([t["unitPrice"] for t in subset]),
                       "median_premium": stats(premiums), "above_daily_median": sum(p > 0 for p in premiums),
                       "sales": [{**t, "date": str(day(t)), "premium": p}
                                 for t, p in zip(subset, premiums)],
                       "asks": [r for token, r in asks.items() if traits.get(token, {}).get(key) == value]})

    t3 = []
    by_tx = groups(clean, lambda t: t["txHash"])
    for tx, batch in by_tx.items():
        if len({t["tokenId"] for t in batch}) < 2:
            continue
        d = day(batch[0])
        other = [t["unitPrice"] for t in by_date[d] if t["txHash"] != tx]
        outcomes = []
        for t in batch:
            resale = next((r for r in by_token[t["tokenId"]]
                           if 0 < r["time"] - t["time"] <= 7 * DAY and r["seller"] == t["buyer"]), None)
            outcome = None if resale is None else net_spread(t["unitPrice"], resale["unitPrice"], args.fee, args.gas)
            outcomes.append({"token": t["tokenId"], "fill": t["unitPrice"], "resale": resale,
                             "net_spread": outcome})
        t3.append({"date": str(d), "transaction": tx, "sales": len(batch),
                   "seller_wallets": len({t["seller"] for t in batch}),
                   "buyer_wallets": len({t["buyer"] for t in batch}),
                   "median": median(t["unitPrice"] for t in batch), "other_median": stats(other),
                   "observed_resales": sum(o["resale"] is not None for o in outcomes),
                   "profitable_resales": sum(o["net_spread"] is not None and o["net_spread"] > 0 for o in outcomes),
                   "outcomes": outcomes})
    t3.sort(key=lambda b: (-b["sales"], b["date"]))

    t4 = []
    for token, spec in config["watchlist"].items():
        key = spec["trait"]
        value = traits.get(token, {}).get(key)
        subset = latest(t for t in trait_trades[(key, value)] if t["tokenId"] != token
                        and floor.get(str(day(t)), 0) > 0)
        recent = [t for t in subset if day(t) >= month]
        if len(recent) >= 5:
            subset = recent
        own = [t for t in by_token[token] if floor.get(str(day(t)), 0) > 0]
        own = own[-3:]

        def adjusted(t):
            return t["unitPrice"] * anchor / floor[str(day(t))]

        comps = [adjusted(t) for t in subset]
        sample = comps + [adjusted(t) for t in own] * 2
        model = None
        if len(sample) >= 3:
            units = quantiles(sample, n=4, method="inclusive")
            model = {"low": units[0], "mid": units[1], "high": units[2]}
        lo, hi = spec.get("range", (model["low"], model["high"]) if model else (None, None))
        ask = asks.get(token, {}).get("price")
        mid = (lo + hi) / 2 if lo is not None and hi is not None else None
        delta = ask - mid if ask is not None and mid is not None else None
        classification = ("unavailable" if delta is None else "below range" if ask < lo
                          else "above range" if ask > hi else "within range")
        listing = spec.get("test_listing", round(mid, 2) if mid is not None else None)
        bid = spec.get("max_bid")
        t4.append({"token": token, "trait": key, "value": value, "ask": ask, "low": lo, "high": hi,
                   "midpoint": mid, "ask_minus_midpoint": delta,
                   "ask_premium": delta / mid if delta is not None else None,
                   "classification": classification, "test_listing": listing,
                   "model": model, "range_source": "analyst override" if "range" in spec else "computed",
                   "exact_sales": [{**t, "adjusted_price": adjusted(t)} for t in own],
                   "comps": [{**t, "adjusted_price": adjusted(t)} for t in subset],
                   "max_bid": bid, "decision": spec.get("decision"),
                   "at_bid_net_spread": net_spread(bid, listing, args.fee, args.gas)
                   if bid is not None and listing is not None else None})
    spot = data["eth_usd"].get(str(as_of), data.get("carried_fx_usd"))
    if spot is None:
        raise ValueError("Missing ETH/USD price for analysis day")
    for row in t4:
        row["holding_screen"] = bid_screen(row, config["watchlist"][row["token"]], spot, args)
    historical = {}
    for days in (30, 60, 90, 180):
        price = data["eth_usd"].get(str(as_of - timedelta(days=days)))
        historical[days] = {"eth_usd": price, "change": spot / price - 1 if price else None}
    focus = next((r for r in t4 if r["token"] == args.fx_token), {})
    entry = args.entry if args.entry is not None else focus.get("max_bid")
    exit_price = args.exit if args.exit is not None else focus.get("test_listing")
    fx = {"spot": spot, "historical": historical, "entry_eth": entry, "exit_eth": exit_price,
          "annual_hurdle": args.hurdle, "token": args.fx_token,
          "chart_rates": [args.downside, 0, args.upside],
          "scenarios": hold_scenarios(entry, exit_price, spot, args.fee, args.gas, args.hurdle, args.monthly)
          if entry is not None and exit_price is not None else []}
    return {"as_of": str(as_of), "fee": args.fee, "gas_eth": args.gas, "qualifying_sales": len(clean),
            "coverage": {"observed_trade_days": len(all_by_date), "first": str(first),
                         "active_orders": len(listings), "distinct_single_ape_listings": len(asks)},
            "market": market, "t1": t1, "t2": t2, "t3": t3,
            "t3_listing_inventory": list(asks_by_seller.values()),
            "t3_multi_item_orders": [r for r in listings if r["items"] > 1], "t4": t4, "fx": fx}


def chart(report, output):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    def save(fig, name):
        fig.tight_layout()
        fig.savefig(output / f"{name}.png", dpi=150)
        plt.close(fig)

    market = report["market"]
    fig, (ax, vol) = plt.subplots(2, 1, figsize=(11, 6), sharex=True)
    x = list(range(len(market)))
    ax.plot(x, [r["floor"] for r in market], label="Listed floor", color="#087c82")
    ax.plot(x, [r["median"] for r in market], label="Median sale", color="#794eaa")
    for i, r in enumerate(market):
        ax.scatter([i] * len(r["sales"]), r["sales"], s=10, alpha=.25, color="#794eaa")
        if r["volume"] is not None:
            vol.bar(i, r["volume"], color="#527da3", hatch="///" if r["partial"] else None)
    ax.set(yscale="log", ylabel="Price (ETH, log scale)", title="BAYC · 30-day market")
    ax.legend()
    vol.set(ylabel="Volume (ETH)", xticks=x[::4], xticklabels=[market[i]["date"][5:] for i in x[::4]])
    save(fig, "market")

    fig, ax = plt.subplots(figsize=(9, 6))
    for i, (name, periods) in enumerate(report["t1"].items()):
        for j, r in enumerate(periods):
            if r["premium"] is not None:
                ax.scatter(r["premium"] * 100, i + (j - .5) * .24, color=["#527da3", "#ac5c39"][j])
                ax.annotate(f"n={r['n']}", (r["premium"] * 100, i + (j - .5) * .24),
                            xytext=(6, 0), textcoords="offset points", va="center")
    ax.axvline(0, color="gray", lw=1)
    ax.set(yticks=range(len(report["t1"])), yticklabels=list(report["t1"]),
           xlabel="Median premium to same-day collection median (%)",
           title="T1 · Bin Builders (blue: earlier period, orange: later period)")
    ax.invert_yaxis()
    save(fig, "t1")

    ranked = sorted((r for r in report["t2"] if r["n"] >= 3),
                    key=lambda r: r["median_premium"], reverse=True)[:12]
    fig, ax = plt.subplots(figsize=(9, 6))
    ax.barh(range(len(ranked)), [r["median_premium"] * 100 for r in ranked], color="#79599c")
    ax.set(yticks=range(len(ranked)), yticklabels=[f"{r['value']} (n={r['n']})" for r in ranked],
           xlabel="Median premium to same-day collection median (%)", title="T2 · Gem Hunters")
    ax.invert_yaxis()
    save(fig, "t2")

    batches = report["t3"][:8]
    fig, ax = plt.subplots(figsize=(9, 5))
    for i, r in enumerate(batches):
        ax.scatter(r["median"], i, color="#087c82", label="Batch median" if i == 0 else None)
        if r["other_median"] is not None:
            ax.scatter(r["other_median"], i, color="#ac5c39", label="Other same-day sales" if i == 0 else None)
            ax.hlines(i, min(r["median"], r["other_median"]), max(r["median"], r["other_median"]), alpha=.25)
    ax.set(yticks=range(len(batches)), yticklabels=[f"{r['date']} · {r['sales']} apes" for r in batches],
           xlabel="Median sale (ETH)", title="T3 · Lot Scouts")
    ax.invert_yaxis()
    if batches:
        ax.legend()
    save(fig, "t3")

    fig, (ax, bx) = plt.subplots(1, 2, figsize=(12, 6), sharey=True)
    colors = {"below range": "#087c82", "within range": "#527da3", "above range": "#ac5c39"}
    rows = sorted(report["t4"], key=lambda r: (r["ask_minus_midpoint"] is None, r["ask_minus_midpoint"] or 0))
    for i, r in enumerate(rows):
        if r["low"] is not None:
            ax.hlines(i, r["low"], r["high"], color="#abc0d1", lw=7)
        if r["test_listing"] is not None:
            ax.scatter(r["test_listing"], i, marker="D", facecolor="white", edgecolor="#527da3")
        if r["ask_minus_midpoint"] is not None:
            color = colors[r["classification"]]
            ax.scatter(r["ask"], i, color=color)
            bx.barh(i, r["ask_minus_midpoint"], color=color)
        else:
            bx.text(0, i, "Ask or range unavailable", va="center")
    ax.set(yticks=range(len(rows)), yticklabels=[f"#{r['token']} {r['value']}" for r in rows],
           xlabel="ETH", title="T4 · Fair range, ask and test listing")
    ax.invert_yaxis()
    bx.axvline(0, color="gray", lw=1)
    bx.set(xlabel="Ask minus fair-value midpoint (ETH)", title="Teal below range · blue within · orange above")
    save(fig, "t4")


def write_bid_csv(report, output):
    import csv

    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["token", "trait_value", "days", "ask_eth", "best_offer_weth",
                         "max_bid_at_test_listing_eth", "max_bid_at_low_comp_eth",
                         "low_comp_clears_best_offer"])
        for row in report["t4"]:
            screen = row["holding_screen"]
            for cap in screen["bid_caps"]:
                writer.writerow([row["token"], row["value"], cap["days"], row["ask"], screen["best_offer"],
                                 cap["test_listing"], cap["low_comp"], cap["low_comp_clears_best_offer"]])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path)
    parser.add_argument("config", type=Path)
    parser.add_argument("--out", type=Path, default=Path("output"))
    parser.add_argument("--fee", type=float, default=.02, help="Combined exit fee as a decimal")
    parser.add_argument("--gas", type=float, default=0, help="Total assumed gas cost in ETH")
    parser.add_argument("--rare-count", type=int, default=250)
    parser.add_argument("--charts", action="store_true")
    parser.add_argument("--fx-token", default="4113")
    parser.add_argument("--entry", type=float)
    parser.add_argument("--exit", type=float)
    parser.add_argument("--hurdle", type=float, default=.05, help="Annual USD opportunity cost")
    parser.add_argument("--downside", type=float, default=-.10, help="Monthly decline used for bid caps and chart")
    parser.add_argument("--upside", type=float, default=.10, help="Monthly gain used in the chart")
    parser.add_argument("--monthly", type=float, nargs="+", default=[-.10, 0, .10])
    args = parser.parse_args()
    values = [args.fee, args.gas, args.hurdle, args.downside, args.upside, *args.monthly]
    optional = [v for v in (args.entry, args.exit) if v is not None]
    if (not all(isfinite(v) for v in values + optional) or not 0 <= args.fee < 1
            or args.gas < 0 or args.hurdle <= -1 or not -1 < args.downside < 0 or args.upside < 0 or any(v <= -1 for v in args.monthly)
            or any(v <= 0 for v in optional) or args.rare_count < 1):
        parser.error("Use finite rates above -100%, a fee in [0, 1), nonnegative gas and positive prices.")
    try:
        data = json.loads(args.snapshot.read_text(encoding="utf-8"))
        config = json.loads(args.config.read_text(encoding="utf-8"))
        report = analyze(data, config, args)
    except (OSError, ValueError, KeyError, TypeError, ZeroDivisionError) as exc:
        parser.error(f"Invalid input: {exc}")
    args.out.mkdir(parents=True, exist_ok=True)
    write_bid_csv(report, args.out / "downside_bid_caps.csv")
    (args.out / "report.json").write_text(json.dumps(report, indent=2, allow_nan=False), encoding="utf-8")
    if args.charts:
        chart(report, args.out)
        from fx_chart import chart_fx
        chart_fx(report, args.out / "eth_usd_hold_scenarios.png")
    print(args.out / "report.json")


if __name__ == "__main__":
    main()
