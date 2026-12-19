import json
import unittest
from datetime import datetime, timedelta

import tracing
from agent import HERE, handle
from claimguard import IST, Order, load_rules

NOW = datetime(2026, 12, 18, 12, tzinfo=IST)
RULES = load_rules(HERE / "rules.json")
LLM = lambda s, u: json.dumps({"order_id": "O1", "reason": "change_of_mind", "amount_rupees": 1500})


class FakeTracer:
    def __init__(self):
        self.spans = []

    def start_as_current_span(self, name):
        tracer = self

        class Context:
            def __enter__(self):
                span = type("Span", (), {"name": name, "attrs": {}})()
                span.set_attribute = span.attrs.__setitem__
                tracer.spans.append(span)
                return span

            def __exit__(self, *args):
                return False
        return Context()


class TracingTests(unittest.TestCase):
    def setUp(self):
        self.orders = {"O1": Order("O1", "C1", "clothing", 150_000, NOW - timedelta(days=5))}

    def tearDown(self):
        tracing._tracer = None

    def test_off_by_default(self):
        self.assertEqual(handle("x", {}, "C1", self.orders, RULES, LLM, NOW).action, "approve")

    def test_records_turn_and_decision(self):
        tracing._tracer = FakeTracer()
        handle("x", {}, "C1", self.orders, RULES, LLM, NOW)
        spans = {s.name: s.attrs for s in tracing._tracer.spans}
        self.assertEqual(spans["claimguard.turn"]["claimguard.action"], "approve")
        self.assertEqual(spans["claimguard.decide"]["claimguard.rules"], "R2")

    def test_broken_tracer_never_breaks_decisions(self):
        tracing._tracer = object()  # has no start_as_current_span
        self.assertEqual(handle("x", {}, "C1", self.orders, RULES, LLM, NOW).action, "approve")


if __name__ == "__main__":
    unittest.main()
