"""Regression checks against the bundled Dec. 8 BAYC snapshot."""
import csv
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from bayc import analyze
from pricing_chat import answer
from pricing_graph import batch_resales, connect, render_token, trait_comps


ROOT = Path(__file__).resolve().parents[1]
SNAPSHOT = ROOT / "dec08_snapshot.json"
WATCHLIST = ROOT / "watchlist.json"


class SnapshotChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        snapshot = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        watchlist = json.loads(WATCHLIST.read_text(encoding="utf-8"))
        args = SimpleNamespace(
            fee=.02, gas=.01, hurdle=.05, rare_count=250, downside=-.10,
            upside=.10, monthly=[-.10, 0, .10], fx_token="4113", entry=None, exit=None,
        )
        cls.report = analyze(snapshot, watchlist, args)
        cls.db = connect(snapshot)

    @classmethod
    def tearDownClass(cls):
        cls.db.close()

    def test_december_batch_and_market_counts(self):
        market = next(r for r in self.report["market"] if r["date"] == "2026-12-03")
        batch = next(r for r in self.report["t3"] if r["date"] == "2026-12-03")
        self.assertEqual(self.report["qualifying_sales"], 1053)
        self.assertEqual(len(self.report["t3"]), 14)
        self.assertEqual((market["sale_count"], market["seller_count"]), (42, 29))
        self.assertEqual((batch["sales"], batch["observed_resales"]), (10, 7))

    def test_comps_use_cutoff_and_distinct_tokens(self):
        rows = trait_comps(self.db, "Diamond Stud", "2026-12-02")
        tokens = [r["token"] for r in rows]
        self.assertIn("5149", tokens)
        self.assertNotIn("3111", tokens)
        self.assertEqual(len(tokens), len(set(tokens)))
        self.assertTrue(all(r["day"] <= "2026-12-02" for r in rows))

    def test_resale_links_same_wallet_and_respects_cutoff(self):
        self.assertFalse(batch_resales(self.db, "2026-12-02", token="6452"))
        row, = batch_resales(self.db, "2026-12-03", token="6452")
        self.assertEqual((row["entry"], row["exit"]), (5.73, 6.45))
        self.assertLess(row["hold_days"], 1)
        graph = render_token(self.db, "6452", "2026-12-03")
        self.assertIn("10-ape batch", graph)
        self.assertIn("6.450 ETH", graph)

    def test_chat_bid_screens_and_historical_request(self):
        at_30 = answer("Which apes are worth bidding on at 30 days?", self.db, self.report)
        self.assertIn("#4113", at_30)
        self.assertIn("#5824", at_30)
        self.assertIn("5.65 WETH ceiling", at_30)
        at_60 = answer("Which apes are worth bidding on at 60 days?", self.db, self.report)
        self.assertIn("No verified offer", at_60)
        historical = answer("What is my max bid on #4113 through 2026-12-03?", self.db, self.report)
        self.assertIn("Ask for historical comps", historical)

    def test_cli_writes_44_bid_caps(self):
        with TemporaryDirectory() as output:
            subprocess.run(
                [sys.executable, str(ROOT / "bayc.py"), str(SNAPSHOT), str(WATCHLIST),
                 "--out", output, "--gas", "0.01"],
                check=True, capture_output=True, text=True,
            )
            with (Path(output) / "downside_bid_caps.csv").open(newline="") as handle:
                caps = list(csv.DictReader(handle))
            self.assertEqual(len(caps), 44)
            target = next(r for r in caps if r["token"] == "4113" and r["days"] == "30")
            self.assertAlmostEqual(float(target["max_bid_at_low_comp_eth"]), 5.70005584)

    def test_chat_and_graph_cli_entry_points(self):
        reply = subprocess.run(
            [sys.executable, str(ROOT / "pricing_chat.py"), str(SNAPSHOT), str(WATCHLIST),
             "--ask", "What's my max bid on #4113 at 60 days?"],
            check=True, capture_output=True, text=True,
        )
        self.assertIn("60-day downside max bid: 5.10 WETH", reply.stdout)
        graph = subprocess.run(
            [sys.executable, str(ROOT / "pricing_graph.py"), str(SNAPSHOT),
             "--through", "2026-12-02", "comps", "Diamond Stud"],
            check=True, capture_output=True, text=True,
        )
        self.assertTrue(json.loads(graph.stdout))


if __name__ == "__main__":
    unittest.main()
