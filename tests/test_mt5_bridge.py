import unittest
from types import SimpleNamespace
from unittest.mock import patch
from scripts.mt5_bridge import market, handler_for
from http.server import HTTPServer
from threading import Thread
from urllib.request import Request, urlopen
from urllib.error import HTTPError


class FakeMT5:
    TIMEFRAME_M5 = 5
    SYMBOL_TRADE_MODE_DISABLED = 0
    def terminal_info(self): return SimpleNamespace(connected=True)
    def account_info(self): return SimpleNamespace(login=123, company="Test broker", currency="USD", balance=100, equity=101, trade_mode=0)
    def symbol_select(self, symbol, selected): return symbol == "EURUSDm"
    def symbol_info(self, symbol): return SimpleNamespace(digits=5, trade_mode=4)
    def symbol_info_tick(self, symbol): return SimpleNamespace(bid=1.1, ask=1.1002, time=1700000000, time_msc=1700000000123)
    def copy_rates_from_pos(self, *args): return [dict(time=1700000000, open=1.1, high=1.2, low=1.0, close=1.15, tick_volume=32)]


class BridgeTests(unittest.TestCase):
    @patch.dict("os.environ", {"MT5_LOGIN": ""})
    def test_real_fields_and_suffix_mapping(self):
        result = market(FakeMT5(), "EURUSD", "EURUSDm", "M5")
        self.assertEqual(result["account"]["account"], "123")
        self.assertEqual(result["candles"][0]["volume"], 32)
        self.assertEqual(result["timestamp"], "2023-11-14T22:13:20.123000+00:00")

    def test_disconnection_never_falls_back(self):
        fake = FakeMT5()
        fake.terminal_info = lambda: None
        with self.assertRaises(ConnectionError): market(fake, "EURUSD", "EURUSDm", "M5")

    @patch.dict("os.environ", {"MT5_LOGIN": "999"})
    def test_wrong_account_rejected(self):
        with self.assertRaises(ConnectionError): market(FakeMT5(), "EURUSD", "EURUSDm", "M5")

    def test_invalid_timeframe(self):
        with self.assertRaises(ValueError): market(FakeMT5(), "EURUSD", "EURUSDm", "BAD")

    def test_http_requires_token(self):
        server = HTTPServer(("127.0.0.1", 0), handler_for(FakeMT5(), "test-token"))
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with self.assertRaises(HTTPError) as error:
                urlopen(Request(f"http://127.0.0.1:{server.server_port}/market"))
            self.assertEqual(error.exception.code, 401)
            error.exception.close()
        finally:
            server.shutdown()
            server.server_close()
            thread.join()


if __name__ == "__main__": unittest.main()
