import os
import unittest
from datetime import datetime, timezone
from types import SimpleNamespace

os.environ.setdefault("SECRET_KEY", "offline-test-secret")
os.environ.setdefault("FERNET_KEY", "offline-test-fernet-key")
os.environ.setdefault("DERIV_APP_ID", "offline-test-app-id")

from app.api.control_security import is_trusted_control_request
from app.trading.recovery import validate_recovered_contract


class ControlSecurityTests(unittest.TestCase):
    def test_control_write_requires_allowed_origin_and_custom_header(self):
        self.assertTrue(is_trusted_control_request("http://localhost:3000", "dashboard-control-v1"))
        self.assertTrue(is_trusted_control_request("http://127.0.0.1:3000", "dashboard-control-v1"))
        self.assertFalse(is_trusted_control_request("http://localhost:3000", None))
        self.assertFalse(is_trusted_control_request(None, "dashboard-control-v1"))
        self.assertFalse(is_trusted_control_request("null", "dashboard-control-v1"))
        self.assertFalse(is_trusted_control_request("https://attacker.example", "dashboard-control-v1"))


class UnknownOrderRecoveryTests(unittest.TestCase):
    def setUp(self):
        self.order = SimpleNamespace(
            symbol="R_100",
            contract_type="CALL",
            stake=1.0,
            submitted_at=datetime.fromtimestamp(1_800_000_000, timezone.utc),
        )
        self.contract = {
            "contract_id": 12345,
            "underlying": "R_100",
            "contract_type": "CALL",
            "buy_price": 1.0,
            "date_start": 1_800_000_001,
        }

    def test_exact_matching_deriv_contract_is_accepted(self):
        validate_recovered_contract(self.order, self.contract, 12345)

    def test_wrong_identity_or_stake_is_rejected(self):
        for field, value in (("contract_id", 23456), ("underlying", "R_50"),
                             ("contract_type", "PUT"), ("buy_price", 3.0)):
            with self.subTest(field=field):
                candidate = {**self.contract, field: value}
                with self.assertRaises(ValueError):
                    validate_recovered_contract(self.order, candidate, 12345)

    def test_contract_that_predates_submission_is_rejected(self):
        candidate = {**self.contract, "date_start": 1_799_999_879}
        with self.assertRaises(ValueError):
            validate_recovered_contract(self.order, candidate, 12345)

    def test_contract_far_after_submission_is_rejected(self):
        candidate = {
            **self.contract,
            "date_start": self.order.submitted_at.timestamp() + 121,
        }
        with self.assertRaises(ValueError):
            validate_recovered_contract(self.order, candidate, 12345)


if __name__ == "__main__":
    unittest.main()
