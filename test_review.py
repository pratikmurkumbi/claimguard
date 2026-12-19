import json
import threading
import unittest

import server
import test_server

DAMAGED = lambda s, u: json.dumps({"order_id": "O2", "reason": "damaged", "amount_rupees": 9000})


class ReviewTests(unittest.TestCase):
    call = test_server.ServerTests.call
    chat = test_server.ServerTests.chat

    def setUp(self):
        self.srv = server.make_server(DAMAGED, 0)
        self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()

    def review(self, item, decision):
        status, raw = self.call("POST", "/api/review", json.dumps({"id": item, "decision": decision}).encode())
        return status, json.loads(raw)

    def test_review_flow(self):
        item = self.chat()[1]["queue"][0]
        self.assertEqual((item["status"], item["order_id"]), ("pending", "O2"))
        status, data = self.review(0, "approve")
        self.assertEqual(status, 200)
        self.assertIn("approved", data["notice"])
        self.assertEqual(data["queue"][0]["status"], "approved")
        self.assertEqual(self.review(0, "reject")[0], 400)  # already decided
        self.assertEqual(self.review(5, "approve")[0], 400)  # no such item
        self.assertEqual(self.review(0, "refund-all")[0], 400)  # unknown decision


if __name__ == "__main__":
    unittest.main()
