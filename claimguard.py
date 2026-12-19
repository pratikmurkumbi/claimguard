"""ClaimGuard core: deterministic refund decisions. No LLM code belongs here."""
import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))
REASONS = {"change_of_mind", "damaged", "wrong_item"}
OUTCOMES = {"approve", "deny", "escalate"}
AUTO_LIMIT_PAISE = 500_000  # approvals above Rs 5,000 need a human


@dataclass(frozen=True)
class Order:
    id: str
    customer_id: str
    category: str
    price_paise: int
    delivered_at: datetime | None
    refunded_paise: int = 0
    open_claim: bool = False


@dataclass(frozen=True)
class Claim:
    reason: str
    amount_paise: int
    opened: bool | None = None  # None = customer has not said


@dataclass(frozen=True)
class Rule:
    id: str
    category: str  # "*" matches every category
    reason: str
    window_days: int
    outcome: str
    requires_unopened: bool = False


@dataclass(frozen=True)
class Decision:
    action: str  # approve | deny | ask | escalate
    explanation: str
    rule_ids: tuple = ()
    audit_hash: str = ""


def load_rules(path):
    with open(path, encoding="utf-8") as f:
        rules = [Rule(**r) for r in json.load(f)]
    ids = set()
    for r in rules:
        if (r.id in ids or r.reason not in REASONS or r.outcome not in OUTCOMES
                or type(r.window_days) is not int or r.window_days < 0
                or type(r.requires_unopened) is not bool):
            raise ValueError(f"invalid or duplicate rule: {r.id}")
        ids.add(r.id)
    return rules


def _evaluate(order, claim, rules, customer_id, now):
    """Return (action, explanation, rule_ids)."""
    # Same reply for missing and foreign orders, so IDs cannot be probed.
    if order is None or order.customer_id != customer_id:
        return "ask", "Order not found on your account. Check the order ID.", ()
    if claim.reason not in REASONS:
        return "escalate", "Unrecognised refund reason.", ()
    if order.open_claim:
        return "escalate", "A claim is already open for this order; a reviewer will follow up.", ()
    if type(claim.amount_paise) is not int or claim.amount_paise <= 0:
        return "ask", "State a valid refund amount.", ()
    if claim.amount_paise > order.price_paise - order.refunded_paise:
        return "deny", "Amount exceeds the refundable balance.", ()
    if order.delivered_at is None or order.delivered_at > now:
        return "escalate", "Delivery is not confirmed.", ()

    matched = [r for r in rules
               if r.reason == claim.reason and r.category in ("*", order.category)]
    if not matched:
        return "escalate", "No policy covers this request.", ()

    days = (now.astimezone(IST).date() - order.delivered_at.astimezone(IST).date()).days
    results = []
    for r in matched:
        if days > r.window_days:
            results.append("deny")
        elif r.requires_unopened and claim.opened is None:
            return "ask", "Has the item been opened?", (r.id,)
        elif r.requires_unopened and claim.opened:
            results.append("deny")
        else:
            results.append(r.outcome)

    ids = tuple(r.id for r in matched)
    if len(set(results)) > 1:
        return "escalate", "Policy conflict: matching rules disagree.", ids
    action = results[0]
    if action == "approve" and claim.amount_paise > AUTO_LIMIT_PAISE:
        return "escalate", "Eligible, but above the automatic approval limit.", ids
    note = " A human must verify this claim." if action == "escalate" else ""
    return action, f"Delivered {days} day(s) ago.{note}", ids


def decide(order, claim, rules, customer_id, now):
    """customer_id must come from the login session, never from chat text."""
    if now.tzinfo is None or (order and order.delivered_at and order.delivered_at.tzinfo is None):
        raise ValueError("datetimes must include a timezone")
    action, explanation, ids = _evaluate(order, claim, rules, customer_id, now)
    record = json.dumps([order and asdict(order), asdict(claim),
                         [asdict(r) for r in rules], customer_id, now, action],
                        default=str, sort_keys=True)
    return Decision(action, explanation, ids, hashlib.sha256(record.encode()).hexdigest())
