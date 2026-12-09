"""LLM intent routing, freeform grounding and credential fallback."""
import json
import os
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from llm_chat import (DEFAULT_MODEL, MAX_TOKENS, canonical, chat, classify,
                      context_for, llm_reply, local_transport, openrouter_key)

ROOT = Path(__file__).resolve().parents[1]


def responder_text(payload):
    return {"choices": [{"message": {"content": payload}}]}


class KeyChecks(unittest.TestCase):
    def test_swarm_key_wins(self):
        lookup = Mock(return_value="swarm-fixture")
        with patch.dict(sys.modules, {"swarm_auth": SimpleNamespace(get_credential=lookup)}):
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "environment-fixture"}):
                self.assertEqual(openrouter_key(), "swarm-fixture")
        lookup.assert_called_once_with("OPENROUTER_API_KEY")

    def test_missing_swarm_key_returns_none_without_reading_environment(self):
        lookup = Mock(return_value=None)
        with patch.dict(sys.modules, {"swarm_auth": SimpleNamespace(get_credential=lookup)}):
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "environment-fixture"}):
                self.assertIsNone(openrouter_key())

    def test_swarm_lookup_error_returns_none_without_reading_environment(self):
        lookup = Mock(side_effect=RuntimeError("provider down"))
        with patch.dict(sys.modules, {"swarm_auth": SimpleNamespace(get_credential=lookup)}):
            with patch.dict(os.environ, {"OPENROUTER_API_KEY": "environment-fixture"}):
                self.assertIsNone(openrouter_key())


class ChatChecks(unittest.TestCase):
    def test_chat_posts_model_messages_and_returns_content(self):
        captured = {}

        def post(url, payload, key):
            captured.update(url=url, payload=payload, key=key)
            return responder_text("hello")

        self.assertEqual(chat([{"role": "user", "content": "hi"}], key="k", model=DEFAULT_MODEL, post=post), "hello")
        self.assertEqual(captured["key"], "k")
        self.assertEqual(captured["payload"]["model"], DEFAULT_MODEL)
        self.assertEqual(captured["payload"]["messages"][0]["content"], "hi")


    def test_default_and_local_transport(self):
        self.assertEqual(DEFAULT_MODEL, "qwen/qwen3.6-35b-a3b")
        post = Mock(return_value=responder_text("local"))
        messages = [{"role": "user", "content": "hi"}]
        self.assertEqual(chat(messages, key=None, model="local-a3b",
                              post=local_transport("http://localhost:8080/v1/", post)), "local")
        post.assert_called_once_with("http://localhost:8080/v1/chat/completions",
                                     {"model": "local-a3b", "messages": messages,
                                      "max_tokens": MAX_TOKENS}, None)


class ClassifyChecks(unittest.TestCase):
    def test_parses_plain_and_fenced_json(self):
        for raw in ('{"intent":"comps","trait":"Diamond Stud","token":null,"cutoff":null,"days":30}',
                    '```json\n{"intent":"comps","trait":"Diamond Stud","days":60}\n```'):
            post = Mock(return_value=responder_text(raw))
            slots = classify("show diamond stud comps", ["Diamond Stud"], key="k", model="m", post=post)
            self.assertEqual(slots["intent"], "comps")
            self.assertEqual(slots["trait"], "Diamond Stud")
        self.assertEqual(slots["days"], 60)

    def test_unknown_intent_and_bad_days_are_sanitized(self):
        post = Mock(return_value=responder_text('{"intent":"poem","days":45}'))
        slots = classify("write me a poem", [], key="k", model="m", post=post)
        self.assertEqual(slots, {"intent": "freeform"})
        post = Mock(return_value=responder_text('{"intent":"screen","days":45}'))
        self.assertEqual(classify("what to bid", [], key="k", model="m", post=post)["days"], 30)


class CanonicalChecks(unittest.TestCase):
    def test_each_intent_maps_to_rule_phrasing(self):
        self.assertEqual(canonical({"intent": "bid_screen", "token": "4113", "days": 60}),
                         "What's my max bid on #4113 at 60 days?")
        self.assertEqual(canonical({"intent": "screen", "days": 90}),
                         "Which apes are worth bidding on at 90 days?")
        self.assertEqual(canonical({"intent": "comps", "trait": "Diamond Stud", "cutoff": "2026-12-03"}),
                         "Show me Diamond Stud comps through 2026-12-03")
        self.assertEqual(canonical({"intent": "resales", "token": "6452"}),
                         "Did #6452 resell within seven days of a batch?")
        self.assertEqual(canonical({"intent": "graph", "token": "6452"}), "graph for #6452")
        self.assertEqual(canonical({"intent": "token_sales", "token": "6452"}), "#6452")
        self.assertIsNone(canonical({"intent": "freeform"}))
        self.assertIsNone(canonical({"intent": "bid_screen"}))


class ReplyChecks(unittest.TestCase):
    def setUp(self):
        import sqlite3
        from pricing_graph import connect
        self.snapshot = json.loads((ROOT / "dec08_snapshot.json").read_text())
        self.db = connect(self.snapshot)
        self.report = {"as_of": self.snapshot["as_of"], "market": [], "t4": []}
        self.addCleanup(self.db.close)

    def test_classified_intent_routes_to_responder(self):
        post = Mock(return_value=responder_text('{"intent":"graph","token":"6452"}'))
        seen = []

        def responder(phrase):
            seen.append(phrase)
            return "mermaid output"

        result = llm_reply("draw 6452 history", self.db, self.report, ["Diamond Stud"],
                           responder, key="k", model="m", post=post)
        self.assertEqual(result, "mermaid output")
        self.assertEqual(seen, ["graph for #6452"])
        post.assert_called_once()

    def test_graph_and_mock_model_routes_preserve_historical_cutoff(self):
        from pricing_chat import answer
        report = {**self.report, "t4": []}
        direct = answer("graph for #6452 through 2026-12-02", self.db, report)
        post = Mock(return_value=responder_text('{"intent":"graph","token":"6452"}'))
        result = llm_reply("Illustrate token 6452 through 2026-12-02", self.db, report, [],
                           lambda phrase: answer(phrase, self.db, report),
                           key=None, model=DEFAULT_MODEL, post=post)
        self.assertEqual(result, direct)
        self.assertNotIn("6.450 ETH", result)

    def test_freeform_gets_grounded_context(self):
        calls = []

        def post(url, payload, key):
            calls.append(payload)
            if len(calls) == 1:
                return responder_text('{"intent":"freeform"}')
            return responder_text("grounded answer")

        result = llm_reply("which ape has the widest ask gap?", self.db, self.report,
                           ["Diamond Stud"], lambda p: "unused", key="k", model="m", post=post)
        self.assertEqual(result, "grounded answer")
        self.assertEqual(len(calls), 2)
        self.assertIn("CONTEXT = ", calls[1]["messages"][1]["content"])

    def test_post_failure_returns_none(self):
        post = Mock(side_effect=TimeoutError("network down"))
        self.assertIsNone(llm_reply("anything", self.db, self.report, [],
                                    lambda p: "unused", key="k", model="m", post=post))


class ContextChecks(unittest.TestCase):
    def test_context_includes_slot_driven_queries(self):
        import json as j
        from pricing_graph import connect
        snapshot = j.loads((ROOT / "dec08_snapshot.json").read_text())
        db = connect(snapshot)
        self.addCleanup(db.close)
        report = {"as_of": snapshot["as_of"], "market": [{"date": "2026-12-08", "floor": 5.559,
                                                         "median": 6.1, "volume": 52.0, "sale_count": 8}],
                  "t4": [{"token": "4113", "value": "Diamond Stud", "ask": 6.369,
                          "low": 6.5, "high": 7.15, "test_listing": 6.99, "classification": "below range"}]}
        ctx = context_for("did it resell in a batch?", db, report,
                          {"token": "6452", "trait": "Diamond Stud"})
        self.assertEqual(ctx["as_of"], "2026-12-08")
        self.assertTrue(ctx["token_sales"])
        self.assertIn("batch_resales", ctx)
        self.assertEqual(ctx["watchlist"][0]["token"], "4113")


    def test_historical_freeform_context_excludes_later_facts(self):
        from pricing_graph import connect
        snapshot = json.loads((ROOT / "dec08_snapshot.json").read_text())
        db = connect(snapshot)
        self.addCleanup(db.close)
        report = {"as_of": "2026-12-08",
                  "market": [{"date": "2026-12-08"}], "t4": [{"token": "6452"}]}
        ctx = context_for("batch history", db, report, {"token": "6452", "cutoff": "2026-12-02"})
        self.assertEqual(ctx["recent_market"], [])
        self.assertEqual(ctx["watchlist"], [])
        self.assertEqual(ctx["token_sales"], [])
        self.assertEqual(ctx["batch_resales"], [])


if __name__ == "__main__":
    unittest.main()
