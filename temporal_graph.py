"""Reconstruct graph facts by event time and knowledge time from snapshot archives."""
from copy import deepcopy
from datetime import date, datetime, time, timezone


def instant(value):
    """Parse an ISO timestamp and require an explicit timezone."""
    stamp = datetime.fromisoformat(value.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Use a timezone-aware timestamp, for example 2026-12-09T01:00:00Z")
    return stamp.astimezone(timezone.utc)


def capture_time(snapshot):
    if snapshot.get("refresh"):
        return instant(snapshot["refresh"]["observed_at"])
    if snapshot.get("observed_at"):
        return instant(snapshot["observed_at"])
    return datetime.combine(date.fromisoformat(snapshot["as_of"]), time.max, timezone.utc)


def sale_instant(sale):
    return datetime.fromtimestamp(sale["time"], timezone.utc)


def as_of_snapshot(baseline, archives, *, valid_at, known_at):
    """Use only captured versions available by known_at and valid by valid_at."""
    captures = sorted(
        ((capture_time(s), s) for s in (baseline, *archives)),
        key=lambda pair: pair[0],
    )
    admitted = [(stamp, s) for stamp, s in captures if stamp <= known_at]
    versions = {}
    best_listings = None
    base_stamp = capture_time(baseline)
    latest_traits = None
    base_sales = {sale["tradeId"]: sale for sale in baseline["trades"]}
    for observed, snapshot in admitted:
        refresh = snapshot.get("refresh")
        if not refresh:
            latest_traits = snapshot
        for sale in snapshot["trades"]:
            prior = versions.get(sale["tradeId"])
            if prior is None:
                # Refresh archives contain the original tape as well. A copy
                # cannot move a baseline observation before its known time.
                first_seen = max(observed, base_stamp) if refresh and base_sales.get(sale["tradeId"]) == sale else observed
                versions[sale["tradeId"]] = (first_seen, first_seen, sale)
            elif prior[2] != sale:
                versions[sale["tradeId"]] = (prior[0], observed, sale)
        listings_refreshed = not refresh or (
            refresh.get("sources", {}).get("listings", {}).get("status") == "refreshed"
        )
        if listings_refreshed and observed <= valid_at:
            best_listings = (observed, snapshot["listings"])

    graph_input = {"traits": {}, "trait_supply": {}, "trades": [], "listings": [],
                   "eth_usd": {}, "as_of": valid_at.date().isoformat()}
    if latest_traits is not None:
        for field in ("traits", "trait_supply"):
            graph_input[field] = deepcopy(latest_traits[field])
    for first_seen, recorded, sale in versions.values():
        valid = sale_instant(sale)
        if valid > valid_at or recorded > known_at or valid > recorded:
            continue
        graph_input["trades"].append({
            **sale, "valid_at": valid.isoformat(),
            "known_at": first_seen.isoformat(), "version_known_at": recorded.isoformat(),
        })
    if best_listings is not None:
        seen, rows = best_listings
        graph_input["listings"] = [{**r, "valid_at": seen.isoformat(), "known_at": seen.isoformat()}
                                   for r in rows]
        graph_input["listings_observed_at"] = seen.isoformat()
    return graph_input
