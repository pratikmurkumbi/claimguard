"""Local demo server. Run: python server.py  then open http://127.0.0.1:8000"""
import json
import os
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import agent
from claimguard import IST, load_rules
from eval import fixtures

CUSTOMER = "C1"  # stands in for a logged-in session
MAX_BODY = 4096
CSP = ("default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; "
       "connect-src 'self'; base-uri 'none'; form-action 'none'")


class Demo:
    def __init__(self, llm):
        self.llm, self.lock = llm, threading.Lock()
        self.rules = load_rules(agent.HERE / "rules.json")
        self.reset()

    def reset(self):
        self.orders, self.state, self.queue = fixtures(), {}, []

    def snapshot(self):
        today = datetime.now(IST).date()
        mine = [{"id": o.id, "category": o.category, "rupees": o.price_paise / 100,
                 "days": (today - o.delivered_at.astimezone(IST).date()).days,
                 "open_claim": o.open_claim}
                for o in self.orders.values() if o.customer_id == CUSTOMER]
        return {"orders": mine, "queue": self.queue}

    def chat(self, message):
        with self.lock:
            now = datetime.now(IST)
            opened = {k for k, o in self.orders.items() if o.open_claim}
            r = agent.handle(message, self.state, CUSTOMER, self.orders, self.rules, self.llm, now)
            if r.action == "escalate":
                new = [k for k, o in self.orders.items() if o.open_claim and k not in opened]
                self.queue.append({"id": len(self.queue), "message": message[:200], "reply": str(r),
                                   "time": now.strftime("%H:%M"), "order_id": new[0] if new else None,
                                   "status": "pending"})
            return {"reply": str(r), "action": r.action}

    def review(self, item_id, decision):
        """Reviewer decision on a queued case. Returns a customer notice, or None if invalid."""
        with self.lock:
            if (type(item_id) is not int or not 0 <= item_id < len(self.queue)
                    or decision not in ("approve", "reject")):
                return None
            item = self.queue[item_id]
            if item["status"] != "pending":
                return None
            item["status"] = "approved" if decision == "approve" else "rejected"
            target = "your claim on " + item["order_id"] if item["order_id"] else "your claim"
            return f"Update: a human reviewer {item['status']} {target}. No money moves in this demo."


def make_server(llm, port=8000):
    demo = Demo(llm)
    page = (agent.HERE / "index.html").read_bytes()

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send(self, code, body, kind="application/json"):
            self.send_response(code)
            for key, value in (("Content-Type", kind), ("Content-Length", str(len(body))),
                               ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
                               ("Content-Security-Policy", CSP)):
                self.send_header(key, value)
            self.end_headers()
            self.wfile.write(body)

        def reply(self, code, data):
            self.send(code, json.dumps(data).encode())

        def trusted(self):  # blocks other sites and DNS-rebinding tricks
            p = self.server.server_port
            hosts = (f"127.0.0.1:{p}", f"localhost:{p}")
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (
                origin is None or origin in tuple("http://" + h for h in hosts))

        def do_GET(self):
            if not self.trusted():
                return self.reply(403, {"error": "forbidden"})
            if self.path == "/":
                return self.send(200, page, "text/html; charset=utf-8")
            if self.path == "/api/state":
                return self.reply(200, demo.snapshot())
            self.reply(404, {"error": "not found"})

        def do_POST(self):
            if not self.trusted():
                return self.reply(403, {"error": "forbidden"})
            if self.path not in ("/api/chat", "/api/reset", "/api/review"):
                return self.reply(404, {"error": "not found"})
            try:
                size = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                size = -1
            if not 0 <= size <= MAX_BODY:
                return self.reply(413, {"error": "bad size"})
            try:
                data = json.loads(self.rfile.read(size) or b"{}")
            except ValueError:
                return self.reply(400, {"error": "bad json"})
            if self.path == "/api/reset":
                demo.reset()
                return self.reply(200, demo.snapshot())
            if self.path == "/api/review":
                notice = demo.review(data.get("id"), data.get("decision")) if isinstance(data, dict) else None
                if notice is None:
                    return self.reply(400, {"error": "bad review"})
                return self.reply(200, {"notice": notice, **demo.snapshot()})
            message = data.get("message") if isinstance(data, dict) else None
            if not isinstance(message, str) or not message.strip():
                return self.reply(400, {"error": "send a message"})
            try:
                self.reply(200, {**demo.chat(message.strip()), **demo.snapshot()})
            except Exception:
                self.reply(500, {"error": "server error"})

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def main():
    agent.load_env()
    try:
        import tracing
        tracing.setup()
    except ImportError:
        tracing = None
    if not os.environ.get("GROQ_API_KEY"):
        raise SystemExit("GROQ_API_KEY is missing from .env")
    server = make_server(agent.groq, 8000)
    print("ClaimGuard demo: http://127.0.0.1:8000   (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if tracing:
            tracing.flush()


if __name__ == "__main__":
    main()
