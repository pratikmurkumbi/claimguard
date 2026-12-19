import http.client
import json
import threading
import unittest

import server

LLM = lambda s, u: json.dumps({"order_id": "O1", "reason": "change_of_mind", "amount_rupees": 1500})


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.srv = server.make_server(LLM, 0)
        self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def call(self, method, path, body=None, host=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port)
        conn.putrequest(method, path, skip_host=True)
        conn.putheader("Host", host or f"127.0.0.1:{self.port}")
        if body is not None:
            conn.putheader("Content-Length", str(len(body)))
        conn.endheaders(body)
        resp = conn.getresponse()
        return resp.status, resp.read()

    def chat(self, message="hi"):
        status, raw = self.call("POST", "/api/chat", json.dumps({"message": message}).encode())
        return status, json.loads(raw)

    def test_page_and_state(self):
        status, body = self.call("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"ClaimGuard", body)
        ids = [o["id"] for o in json.loads(self.call("GET", "/api/state")[1])["orders"]]
        self.assertNotIn("O3", ids)  # another customer's order is hidden

    def test_approve_then_duplicate_goes_to_queue(self):
        status, data = self.chat()
        self.assertEqual((status, data["action"], data["queue"]), (200, "approve", []))
        status, data = self.chat()
        self.assertEqual(data["action"], "escalate")
        self.assertEqual(len(data["queue"]), 1)

    def test_rejects_bad_requests(self):
        self.assertEqual(self.call("GET", "/", host="evil.example:80")[0], 403)
        self.assertEqual(self.call("POST", "/api/chat", b"x" * 5000)[0], 413)
        self.assertEqual(self.call("POST", "/api/chat", b"{nope")[0], 400)
        self.assertEqual(self.call("POST", "/api/chat", b"{}")[0], 400)
        self.assertEqual(self.call("GET", "/nope")[0], 404)


if __name__ == "__main__":
    unittest.main()
