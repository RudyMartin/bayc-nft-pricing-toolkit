"""Check event-time and knowledge-time filtering independently."""
import json
from pathlib import Path
import unittest

from pricing_graph import connect, token_sales
from temporal_graph import as_of_snapshot, instant

ROOT = Path(__file__).resolve().parents[1]


class TemporalGraphChecks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.base = json.loads((ROOT / "dec08_snapshot.json").read_text(encoding="utf-8"))

    def project(self, valid, known, *archives):
        return as_of_snapshot(self.base, archives, valid_at=instant(valid), known_at=instant(known))

    def test_intraday_valid_time_and_bundled_knowledge_cutoff(self):
        valid = "2026-12-03T17:00:00Z"
        before = self.project(valid, "2026-12-03T17:00:00Z")
        self.assertFalse(before["trades"])
        after = self.project(valid, "2026-12-09T00:00:00Z")
        db = connect(after)
        self.addCleanup(db.close)
        rows = token_sales(db, "6452", "2026-12-03")
        self.assertEqual([r["eth"] for r in rows], [5.73])
        self.assertEqual(rows[0]["valid_at"], "2026-12-03T16:16:11+00:00")
        self.assertEqual(rows[0]["known_at"], "2026-12-08T23:59:59.999999+00:00")

    def test_corrected_sale_only_visible_after_archive_capture(self):
        original = next(t for t in self.base["trades"] if t["tokenId"] == "6452"
                        and round(t["unitPrice"], 2) == 5.73)
        archive = {"refresh": {"observed_at": "2026-12-09T02:00:00Z", "sources": {}},
                   "trades": [{**original, "unitPrice": 5.74}], "listings": []}
        valid = "2026-12-03T17:00:00Z"
        before = self.project(valid, "2026-12-09T01:00:00Z", archive)
        after = self.project(valid, "2026-12-09T03:00:00Z", archive)
        old = next(t for t in before["trades"] if t["tradeId"] == original["tradeId"])
        new = next(t for t in after["trades"] if t["tradeId"] == original["tradeId"])
        self.assertAlmostEqual(old["unitPrice"], 5.73)
        self.assertEqual(new["unitPrice"], 5.74)
        self.assertEqual(new["known_at"], old["known_at"])
        self.assertEqual(new["version_known_at"], "2026-12-09T02:00:00+00:00")

    def test_listings_use_observation_and_ignore_stale_copies(self):
        fresh = {"refresh": {"observed_at": "2026-12-09T02:00:00Z",
                             "sources": {"listings": {"status": "refreshed"}}},
                 "trades": [], "listings": [{**self.base["listings"][0], "price": 6.25}]}
        stale = {"refresh": {"observed_at": "2026-12-09T03:00:00Z",
                             "sources": {"listings": {"status": "unavailable"}}},
                 "trades": [], "listings": self.base["listings"]}
        early = self.project("2026-12-09T01:00:00Z", "2026-12-09T04:00:00Z", fresh, stale)
        later = self.project("2026-12-09T04:00:00Z", "2026-12-09T04:00:00Z", stale, fresh)
        self.assertEqual(early["listings"][0]["price"], self.base["listings"][0]["price"])
        self.assertEqual(later["listings"][0]["price"], 6.25)
        self.assertEqual(later["listings_observed_at"], "2026-12-09T02:00:00+00:00")
