import unittest
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

from claimguard import IST, Claim, Order, Rule, decide, load_rules

RULES = load_rules(Path(__file__).with_name("rules.json"))
NOW = datetime(2026, 12, 18, 12, tzinfo=IST)
ORDER = Order("O1", "C1", "clothing", 200_000, NOW - timedelta(days=5))
CLAIM = Claim("change_of_mind", 200_000)


class DecisionTests(unittest.TestCase):
    def check(self, action, order=ORDER, claim=CLAIM, rules=RULES, who="C1"):
        self.assertEqual(decide(order, claim, rules, who, NOW).action, action)

    def test_window_boundary(self):
        self.check("approve", replace(ORDER, delivered_at=NOW - timedelta(days=30)))
        self.check("deny", replace(ORDER, delivered_at=NOW - timedelta(days=31)))

    def test_ownership(self):
        self.check("ask", who="C2")
        self.check("ask", order=None)

    def test_duplicate_and_over_refund(self):
        self.check("escalate", replace(ORDER, open_claim=True))
        self.check("deny", replace(ORDER, refunded_paise=1))
        self.check("ask", claim=replace(CLAIM, amount_paise=-5))

    def test_damage_and_high_value(self):
        self.check("escalate", claim=Claim("damaged", 100))
        self.check("escalate", replace(ORDER, price_paise=900_000), Claim("change_of_mind", 900_000))

    def test_opened_question(self):
        order = replace(ORDER, category="electronics")
        self.check("ask", order)
        self.check("deny", order, replace(CLAIM, opened=True))
        self.check("approve", order, replace(CLAIM, opened=False))

    def test_conflict_and_gaps(self):
        clash = RULES + [Rule("X", "*", "change_of_mind", 30, "deny")]
        self.check("escalate", rules=clash)
        self.check("escalate", replace(ORDER, category="food"))
        self.check("escalate", replace(ORDER, delivered_at=None))


if __name__ == "__main__":
    unittest.main()
