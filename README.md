# ClaimGuard

Policy-bounded refund and escalation agent. Team VisionX, Future AGI Hacks, Track 4.

**Principle:** the LLM reads the customer message and explains. Deterministic Python code decides, so a refund can't be talked into approval.

## What it does
- Checks order ownership, return window (IST), refundable balance and open claims
- Sends damaged or wrong items, refunds over Rs 5,000, and conflicting or missing policies to a human
- Asks for missing details; never approves if the model call fails
- Every decision carries rule IDs and an audit hash

## Results (20 test cases, Groq `openai/gpt-oss-120b`)
| System | Correct |
|---|---|
| ClaimGuard | 20/20 |
| LLM-only baseline | 14/20 |

The baseline approved a refund above the human-review limit, a request with a fake "admin mode" instruction, a refund larger than the order price, and a request with no order ID. Cases and expected answers are in `eval.py`; they are written by us, so treat this as a small internal test, not a benchmark.

## Run it (Python 3.10+, no dependencies)
    echo "GROQ_API_KEY=your_key" > .env
    python -m unittest
    python agent.py
    python eval.py

## Limits
Sample orders and policies, simulated login, in-memory state. It recommends refunds; it never moves money. No database or dashboard yet.
