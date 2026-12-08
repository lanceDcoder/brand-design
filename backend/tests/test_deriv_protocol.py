"""Offline protocol checks; these tests never connect to or trade with Deriv."""
import os
import unittest

os.environ.setdefault("SECRET_KEY", "test-only-secret")
os.environ.setdefault("FERNET_KEY", "test-only-fernet-key")
os.environ.setdefault("DERIV_APP_ID", "test-app-id")
os.environ["DEBUG"] = "false"

from app.trading.broker import DerivClient  # noqa: E402


class DerivProtocolTests(unittest.IsolatedAsyncioTestCase):
    async def test_proposal_uses_current_underlying_symbol_field(self):
        client = DerivClient()
        client.currency = "USD"
        captured = {}

        async def fake_send(request, timeout=10.0):
            captured.update(request)
            return {"proposal": {"id": "proposal-123", "ask_price": "1.00"}}

        client._send_request = fake_send
        proposal = await client.get_proposal("CALL", "R_100", 1.0, 5)

        self.assertEqual(proposal["id"], "proposal-123")
        self.assertEqual(captured["underlying_symbol"], "R_100")
        self.assertNotIn("symbol", captured)
        self.assertEqual(captured["basis"], "stake")

    async def test_purchase_uses_proposal_id_and_ask_price(self):
        client = DerivClient()
        client.currency = "USD"
        requests = []

        async def fake_send(request, timeout=10.0):
            requests.append(dict(request))
            if request.get("proposal"):
                return {"proposal": {"id": "proposal-123", "ask_price": "1.25"}}
            return {"buy": {"contract_id": 987, "buy_price": "1.25", "payout": "2.30"}}

        client._send_request = fake_send
        result = await client.buy_contract("PUT", "R_100", 1.0, 5, "signal-1")

        self.assertEqual(result["status"], "confirmed")
        self.assertEqual(result["contract_id"], 987)
        self.assertEqual(requests[1]["buy"], "proposal-123")
        self.assertEqual(requests[1]["price"], 1.25)
        self.assertNotIn("parameters", requests[1])

    async def test_transport_failure_after_buy_submission_remains_unknown_when_connected(self):
        client = DerivClient()
        client.is_connected = True

        async def fake_proposal(*args):
            return {"id": "proposal-123", "ask_price": "1.00"}

        async def fail_during_buy(*args, **kwargs):
            raise OSError("response wait interrupted")

        client.get_proposal = fake_proposal
        client._send_request = fail_during_buy
        result = await client.buy_contract("CALL", "R_100", 1.0, 5, "signal-uncertain")

        self.assertEqual(result["status"], "unknown")
        self.assertIn("signal-uncertain", client._sent_buy_requests)

    async def test_proposal_failure_is_rejected_before_buy_submission(self):
        client = DerivClient()

        async def fail_proposal(*args):
            raise RuntimeError("proposal unavailable")

        client.get_proposal = fail_proposal
        result = await client.buy_contract("CALL", "R_100", 1.0, 5, "signal-no-proposal")

        self.assertEqual(result["status"], "rejected")
        self.assertNotIn("signal-no-proposal", client._sent_buy_requests)

    async def test_recovery_queries_details_for_the_supplied_contract_id(self):
        client = DerivClient()
        captured = {}

        async def fake_send(request, timeout=10.0):
            captured.update(request)
            return {"proposal_open_contract": {"contract_id": 987, "status": "open"}}

        client._send_request = fake_send
        details = await client.get_contract_details(987)

        self.assertEqual(details["contract_id"], 987)
        self.assertEqual(captured, {"proposal_open_contract": 1, "contract_id": 987})

    def test_only_deriv_demo_websocket_urls_are_accepted(self):
        DerivClient._validate_demo_ws_url(
            "wss://api.derivws.com/trading/v1/options/ws/demo?otp=one-time"
        )
        for url in (
            "wss://api.derivws.com/trading/v1/options/ws/real?otp=one-time",
            "wss://attacker.example/trading/v1/options/ws/demo?otp=one-time",
            "https://api.derivws.com/trading/v1/options/ws/demo?otp=one-time",
        ):
            with self.subTest(url=url), self.assertRaises(RuntimeError):
                DerivClient._validate_demo_ws_url(url)


if __name__ == "__main__":
    unittest.main()
