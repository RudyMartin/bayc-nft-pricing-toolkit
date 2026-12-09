"""Refresh adapters, missing credentials, and snapshot replay."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.error import HTTPError

from live_data import BAYC, COINBASE_TICKER, WETH, archive, opensea_key, refresh
from pricing_chat import data_status

ROOT = Path(__file__).resolve().parents[1]
NOW = datetime(2026, 12, 9, 1, tzinfo=timezone.utc)
BUYER = "0x" + "1" * 40
SELLER = "0x" + "2" * 40


class CredentialChecks(unittest.TestCase):
    def test_swarm_key_wins(self):
        lookup = Mock(return_value="swarm-fixture")
        with patch.dict(sys.modules, {"swarm_auth": SimpleNamespace(get_credential=lookup)}):
            with patch.dict(os.environ, {"OPENSEA_API_KEY": "environment-fixture"}):
                self.assertEqual(opensea_key(), "swarm-fixture")
        lookup.assert_called_once_with("OPENSEA_API_KEY")

    def test_missing_swarm_key_returns_none_without_reading_environment(self):
        lookup = Mock(return_value=None)
        with patch.dict(sys.modules, {"swarm_auth": SimpleNamespace(get_credential=lookup)}):
            with patch.dict(os.environ, {"OPENSEA_API_KEY": "environment-fixture"}):
                self.assertIsNone(opensea_key())

    def test_swarm_lookup_error_returns_none_without_reading_environment(self):
        lookup = Mock(side_effect=RuntimeError("credential provider unavailable"))
        with patch.dict(sys.modules, {"swarm_auth": SimpleNamespace(get_credential=lookup)}):
            with patch.dict(os.environ, {"OPENSEA_API_KEY": "environment-fixture"}):
                self.assertIsNone(opensea_key())


class RefreshChecks(unittest.TestCase):
    def setUp(self):
        self.snapshot = json.loads((ROOT / "dec08_snapshot.json").read_text())
        self.config = json.loads((ROOT / "watchlist.json").read_text())
        self.calls = []

    def test_public_fx_only_and_archive_replay(self):
        def request(url, key=None):
            self.calls.append((url, key))
            self.assertIsNone(key)
            return {"price": "1435.50", "time": NOW.isoformat()}

        snapshot, config = refresh(self.snapshot, self.config, now=NOW, request=request)
        self.assertEqual(self.calls, [(COINBASE_TICKER, None)])
        self.assertEqual(snapshot["eth_usd"]["2026-12-09"], 1435.50)
        self.assertEqual(snapshot["listings"], self.snapshot["listings"])
        self.assertNotIn("best_offer", config["watchlist"]["4113"])
        self.assertIn("best_offer", self.config["watchlist"]["4113"])
        self.assertIn("Listings: 2026-12-08 baseline", data_status(snapshot))
        with TemporaryDirectory() as directory:
            path = archive(Path(directory), snapshot, config)
            replay = json.loads(path.read_text())
            self.assertEqual(replay, {"snapshot": snapshot, "watchlist": config})
            self.assertIn("Data: Replay", data_status(replay["snapshot"], replay=True))

    def test_auth_failure_does_not_refresh_or_reuse_offers(self):
        def request(url, key=None):
            if url == COINBASE_TICKER:
                raise OSError("temporary network failure")
            self.assertEqual(key, "fixture-key")
            raise HTTPError(url, 401, "Unauthorized", {}, None)

        snapshot, config = refresh(self.snapshot, self.config, key="fixture-key", now=NOW, request=request)
        self.assertEqual(snapshot["refresh"]["sources"]["sales"]["detail"], "HTTP 401")
        self.assertEqual(snapshot["carried_fx_usd"], self.snapshot["eth_usd"]["2026-12-08"])
        self.assertNotIn("2026-12-09", snapshot["eth_usd"])
        self.assertNotIn("best_offer", config["watchlist"]["4113"])
        self.assertNotIn("fixture-key", json.dumps(snapshot))

    def test_authenticated_pages_and_deduplication(self):
        order = {"price": {"currency": "WETH", "decimals": 18, "value": "5500000000000000000"}}
        event = {"chain": "ethereum", "closing_date": int(NOW.timestamp()), "quantity": 1,
                 "nft": {"contract": BAYC, "identifier": "4113"},
                 "payment": {"token_address": WETH, "symbol": "WETH", "decimals": 18,
                             "quantity": "6000000000000000000"},
                 "transaction": "0x" + "a" * 64, "order_hash": "0x" + "b" * 64,
                 "buyer": BUYER, "seller": SELLER}
        listing = {
            "protocol_data": {"parameters": {"offerer": SELLER, "offer": [
                {"token": BAYC, "itemType": 2, "identifierOrCriteria": "4113",
                 "startAmount": "1", "endAmount": "1"}]}},
            "price": {"current": {"currency": "ETH", "decimals": 18,
                                  "value": "6200000000000000000"}},
        }

        def request(url, key=None):
            self.calls.append((url, key))
            if url == COINBASE_TICKER:
                self.assertIsNone(key)
                return {"price": "1434", "time": NOW.isoformat()}
            self.assertEqual(key, "fixture-key")
            if url.endswith("/stats"):
                return {"total": {"floor_price": 5.61, "floor_price_symbol": "ETH"}}
            if "/events/" in url:
                return {"asset_events": [event], "next": None if "next=second" in url else "second"}
            if "/listings/" in url:
                return {"listings": [listing]}
            return order

        snapshot, config = refresh(self.snapshot, self.config, key="fixture-key", now=NOW, request=request)
        self.assertEqual(sum(t["txHash"] == event["transaction"] for t in snapshot["trades"]), 1)
        self.assertEqual(snapshot["current_floor"], 5.61)
        self.assertEqual(snapshot["listings"][0]["price"], 6.2)
        self.assertEqual(config["watchlist"]["4113"]["best_offer"], 5.5)
        self.assertTrue(any("next=second" in url for url, _ in self.calls))
