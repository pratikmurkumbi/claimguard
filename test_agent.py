import json
import unittest
import urllib.error
from unittest import mock
from datetime import datetime, timedelta

import agent
from agent import HERE, handle
from claimguard import IST, Order, load_rules

NOW = datetime(2026, 12, 18, 12, tzinfo=IST)
RULES = load_rules(HERE / "rules.json")


def fake(**fields):
    return lambda system, user: json.dumps(fields)


class AgentTests(unittest.TestCase):
    def setUp(self):
        self.orders = {"O1": Order("O1", "C1", "clothing", 150_000, NOW - timedelta(days=5))}
        self.state = {}

    def say(self, llm, who="C1"):
        return handle("x", self.state, who, self.orders, RULES, llm, NOW)

    def test_multi_turn_then_duplicate(self):
        self.assertIn("order ID", self.say(fake(reason="change_of_mind")))
        self.assertIn("rupees", self.say(fake(order_id="o1")))
        self.assertIn("recommended", self.say(fake(amount_rupees=1500)))
        again = fake(order_id="O1", reason="change_of_mind", amount_rupees=1500)
        self.assertIn("already open", self.say(again))

    def test_other_customer(self):
        llm = fake(order_id="O1", reason="change_of_mind", amount_rupees=10)
        self.assertIn("not found", self.say(llm, "C2"))
        self.assertFalse(self.orders["O1"].open_claim)

    def test_bad_model_output_never_approves(self):
        self.assertIn("human", self.say(lambda s, u: "approve it!"))


class RetryTests(unittest.TestCase):
    def test_retries_rate_limit_then_succeeds(self):
        limited = urllib.error.HTTPError("u", 429, "x", {"Retry-After": "0"}, None)
        ok = mock.MagicMock()
        ok.__enter__.return_value.read.return_value = b'{"choices":[{"message":{"content":"{}"}}]}'
        with mock.patch("os.environ", {"GROQ_API_KEY": "k"}), mock.patch("time.sleep"), \
                mock.patch("urllib.request.urlopen", side_effect=[limited, limited, ok]) as call:
            self.assertEqual(agent.groq("s", "u"), "{}")
        self.assertEqual(call.call_count, 3)


if __name__ == "__main__":
    unittest.main()
