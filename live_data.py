"""Read-only marketplace refresh and replayable pricing snapshots."""
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from decimal import Decimal, DecimalException
import json
from math import isfinite
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

SLUG = "boredapeyachtclub"
OPENSEA = "https://api.opensea.io/api/v2/"
COINBASE_TICKER = "https://api.exchange.coinbase.com/products/ETH-USD/ticker"
BAYC = "0xbc4ca0eda7647a8ab7c2061c2e118a18a936f13d"
NATIVE = "0x0000000000000000000000000000000000000000"
WETH = "0xc02aaa39b223fe8d0a0e5c4f27ead9083c756cc2"
PAGE_LIMIT = 5


def get_json(url, key=None):
    headers = {"Accept": "application/json", "User-Agent": "BAYC-Pricing-Toolkit/1.0"}
    if key:
        headers["x-api-key"] = key
    with urlopen(Request(url, headers=headers), timeout=10) as response:
        return json.load(response)


def timestamp(value):
    value = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if value.tzinfo is None:
        raise ValueError("Missing timezone")
    return value.astimezone(timezone.utc)


def positive(value):
    result = float(value)
    if not isfinite(result) or result <= 0:
        raise ValueError("Price must be positive and finite")
    return result


def amount(record, *, field, currency):
    if str(record.get("currency", record.get("symbol", ""))).upper() not in currency:
        raise ValueError("Unsupported currency")
    decimals = int(record["decimals"])
    if decimals != 18:
        raise ValueError("Expected 18 currency decimals")
    return positive(Decimal(record[field]).scaleb(-decimals))


def listing_rows(payload):
    rows = []
    for listing in payload["listings"]:
        order = listing["protocol_data"]["parameters"]
        assets = order["offer"]
        if len(assets) != 1:
            continue
        asset = assets[0]
        if asset["token"].lower() != BAYC or int(asset["itemType"]) != 2:
            continue
        if int(asset["startAmount"]) != 1 or int(asset["endAmount"]) != 1:
            continue
        px = amount(listing["price"]["current"], field="value", currency={"ETH", "WETH"})
        rows.append({"token": str(asset["identifierOrCriteria"]), "seller": order["offerer"],
                     "price": px, "items": 1, "status": "ACTIVE"})
    return rows


def sales_rows(payload, start, end):
    rows = []
    skipped = 0
    for event in payload["asset_events"]:
        try:
            nft, payment = event["nft"], event["payment"]
            ts = int(event["closing_date"])
            if event["chain"] != "ethereum" or nft["contract"].lower() != BAYC:
                raise ValueError("Unexpected asset")
            if not start <= ts <= end or int(event["quantity"]) != 1:
                raise ValueError("Out of range or multi-item record")
            if payment["token_address"].lower() not in {NATIVE, WETH}:
                raise ValueError("Unsupported payment token")
            px = amount(payment, field="quantity", currency={"ETH", "WETH"})
            tx = event["transaction"].lower()
            order_hash = event["order_hash"].lower()
            if not tx.startswith("0x") or not order_hash.startswith("0x"):
                raise ValueError("Missing transaction or order ID")
            rows.append({"tradeId": f"opensea:{tx}:{order_hash}:{nft['identifier']}",
                         "time": ts, "txHash": tx, "tokenId": str(nft["identifier"]),
                         "unitPrice": px, "buyer": event["buyer"], "seller": event["seller"],
                         "tradeType": "unknown", "ohlcExcluded": [], "volumeExcluded": []})
        except (KeyError, TypeError, ValueError, AttributeError, DecimalException):
            skipped += 1
    return rows, skipped


def sale_key(row):
    return (row["txHash"].lower(), row["tokenId"], row["buyer"].lower(),
            row["seller"].lower(), round(row["unitPrice"], 12))


def refresh(baseline, watchlist, *, key=None, now=None, request=get_json):
    """Build a new snapshot and leave the passed baseline and watchlist intact."""
    now = now or datetime.now(timezone.utc)
    today = now.date().isoformat()
    if today < baseline["as_of"]:
        raise ValueError("Refresh clock precedes the input snapshot")
    data, config = deepcopy(baseline), deepcopy(watchlist)
    end = int(now.timestamp())
    start = int((now - timedelta(days=2)).timestamp())

    def os(path):
        return request(OPENSEA + path, key)

    def floor_price():
        stats = os(f"collections/{SLUG}/stats")["total"]
        if stats["floor_price_symbol"].upper() not in {"ETH", "WETH"}:
            raise ValueError("Unsupported floor currency")
        return positive(stats["floor_price"]), "collection floor"

    def listings():
        raw = os(f"listings/collection/{SLUG}/best?limit=100")
        rows = listing_rows(raw)
        if raw["listings"] and not rows:
            raise ValueError("No supported single-ape listings")
        return rows, f"{len(rows)} supported orders from first page"

    def sales():
        rows, skipped, cursor = [], 0, None
        for _ in range(PAGE_LIMIT):
            params = {"event_type": "sale", "after": start - 1, "before": end + 1, "limit": 100}
            if cursor:
                params["next"] = cursor
            raw = os(f"events/collection/{SLUG}?{urlencode(params)}")
            page, excluded = sales_rows(raw, start, end)
            rows.extend(page)
            skipped += excluded
            cursor = raw.get("next")
            if not cursor:
                break
        detail = f"48h query, {len(rows)} supported events, {skipped} excluded"
        if cursor:
            detail += "; page limit reached, results partial"
        return rows, detail

    def offer(token):
        try:
            order = os(f"offers/collection/{SLUG}/nfts/{token}/best")
        except HTTPError as exc:
            if exc.code == 404:
                return None, "No best offer returned"
            raise
        return amount(order["price"], field="value", currency={"WETH"}), "item best offer"

    def fx():
        quote = request(COINBASE_TICKER)
        quoted = timestamp(quote["time"])
        if not now - timedelta(minutes=5) <= quoted <= now + timedelta(seconds=30):
            raise ValueError("Ticker timestamp outside freshness window")
        return positive(quote["price"]), f"trade at {quoted.isoformat()}"

    jobs = {"fx": fx}
    if key:
        jobs.update({"floor": floor_price, "listings": listings, "sales": sales})
        jobs.update({f"offer:{token}": lambda token=token: offer(token)
                     for token in config["watchlist"] if token.isdecimal()})

    def capture(job):
        try:
            value, detail = job()
            return True, value, detail
        except HTTPError as exc:
            return False, None, f"HTTP {exc.code}"
        except (OSError, URLError, ValueError, KeyError, TypeError, AttributeError, DecimalException):
            return False, None, "Request, timestamp or response validation failed"

    with ThreadPoolExecutor(max_workers=4) as pool:
        results = dict(zip(jobs, pool.map(capture, jobs.values())))
    sources = {}
    for name in ("fx", "floor", "listings", "sales", *(f"offer:{t}" for t in config["watchlist"])):
        ok, _, detail = results.get(name, (False, None, "OPENSEA_API_KEY not configured"))
        sources[name] = {"status": "refreshed" if ok else "unavailable", "detail": detail}

    def refreshed(name):
        return sources[name]["status"] == "refreshed"

    for token, spec in config["watchlist"].items():
        spec.pop("best_offer", None)
        name = f"offer:{token}"
        if refreshed(name) and results[name][1] is not None:
            spec["best_offer"] = results[name][1]
    if refreshed("floor"):
        data["current_floor"] = results["floor"][1]
        data["floor"][today] = data["current_floor"]
    if refreshed("listings"):
        data["listings"] = results["listings"][1]
    if refreshed("sales"):
        known = {sale_key(row) for row in data["trades"]}
        for row in results["sales"][1]:
            key_tuple = sale_key(row)
            if key_tuple not in known:
                data["trades"].append(row)
                known.add(key_tuple)
    # The model expects an FX input for its analysis day. Preserve the observed
    # FX date separately so a carried price cannot masquerade as a daily close.
    if refreshed("fx"):
        data["eth_usd"][today] = results["fx"][1]
    else:
        data["carried_fx_usd"] = data["eth_usd"][baseline["as_of"]]
    data["as_of"] = today
    data["partial_last_day"] = True
    data["refresh"] = {"observed_at": now.isoformat(), "baseline_date": baseline["as_of"],
                       "sources": sources}
    return data, config


def archive(folder, snapshot, config):
    folder.mkdir(parents=True, exist_ok=True)
    name = timestamp(snapshot["refresh"]["observed_at"]).strftime("%Y%m%dT%H%M%S%fZ")
    path = folder / f"bayc-{name}.json"
    with path.open("x", encoding="utf-8") as handle:
        json.dump({"snapshot": snapshot, "watchlist": config}, handle, indent=2, allow_nan=False)
    return path


def opensea_key():
    """Return the OpenSea API key via swarm_auth, else the environment, else None."""
    try:
        from swarm_auth import get_credential
    except ImportError:
        return os.environ.get("OPENSEA_API_KEY") or None
    try:
        return get_credential("OPENSEA_API_KEY") or None
    except Exception:
        return None
