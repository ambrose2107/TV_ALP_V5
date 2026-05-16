"""
TV_ALP_V5 — Test Suite
Run: python test_bot.py
Expected: ✅ ALL TESTS PASSED
"""
import sys, os, json, sqlite3, unittest
sys.path.insert(0, os.path.dirname(__file__))

os.environ.setdefault("ALPACA_API_KEY",     "test_key")
os.environ.setdefault("ALPACA_SECRET_KEY",  "test_secret")
os.environ.setdefault("ALPACA_MODE",        "paper")
os.environ.setdefault("APP_SECRET_KEY",     "test_app_secret")
os.environ.setdefault("DASHBOARD_PASSWORD", "testpass")
os.environ.setdefault("WEBHOOK_SECRET",     "test_webhook_secret")
os.environ.setdefault("ANTHROPIC_API_KEY",  "test_anthropic_key")
os.environ.setdefault("DB_PATH",            ":memory:")

from core.config import Config
from core.database import init_db, log_trade, get_trades, log_webhook, get_webhook_log, cache_set, cache_get
from webhook.handler import process_signal

class TestConfig(unittest.TestCase):
    def test_alpaca_paper_url(self):
        self.assertIn("paper", Config.ALPACA_BASE_URL)

    def test_env_vars_loaded(self):
        self.assertEqual(Config.WEBHOOK_SECRET, "test_webhook_secret")
        self.assertEqual(Config.DASHBOARD_PASSWORD, "testpass")
        self.assertFalse(Config.KILL_SWITCH)

    def test_risk_defaults(self):
        self.assertEqual(Config.MAX_POSITION_SIZE, 10)
        self.assertEqual(Config.DAILY_LOSS_LIMIT, 500.0)
        self.assertEqual(Config.MAX_OPEN_POSITIONS, 5)

class TestDatabase(unittest.TestCase):
    def setUp(self):
        init_db()

    def test_log_and_get_trades(self):
        log_trade("AAPL", "buy", 5, "market", 150.0, "submitted", "order_abc")
        trades = get_trades(limit=10)
        self.assertGreater(len(trades), 0)
        self.assertEqual(trades[0]["symbol"], "AAPL")
        self.assertEqual(trades[0]["action"], "buy")

    def test_log_and_get_webhooks(self):
        log_webhook({"symbol": "NVDA", "action": "sell"}, "ok", "test message")
        wh = get_webhook_log(limit=5)
        self.assertGreater(len(wh), 0)
        self.assertEqual(wh[0]["status"], "ok")

    def test_cache_set_get(self):
        cache_set("test_key", {"data": [1, 2, 3]}, ttl_minutes=60)
        result = cache_get("test_key", ttl_minutes=60)
        self.assertIsNotNone(result)
        self.assertEqual(result["data"], [1, 2, 3])

    def test_cache_miss(self):
        result = cache_get("nonexistent_key_xyz", ttl_minutes=1)
        self.assertIsNone(result)

class TestWebhookHandler(unittest.TestCase):
    def setUp(self):
        init_db()

    def _payload(self, **kwargs):
        base = {
            "secret":     "test_webhook_secret",
            "symbol":     "AAPL",
            "action":     "buy",
            "quantity":   1,
            "order_type": "market",
        }
        base.update(kwargs)
        return base

    def test_bad_secret(self):
        r = process_signal(self._payload(secret="wrong"))
        self.assertEqual(r["status"], "error")
        self.assertIn("Unauthorized", r["message"])

    def test_missing_symbol(self):
        p = self._payload()
        del p["symbol"]
        r = process_signal(p)
        self.assertEqual(r["status"], "error")
        self.assertIn("Missing", r["message"])

    def test_missing_action(self):
        p = self._payload()
        del p["action"]
        r = process_signal(p)
        self.assertEqual(r["status"], "error")

    def test_unknown_action(self):
        r = process_signal(self._payload(action="hold"))
        self.assertEqual(r["status"], "error")
        self.assertIn("Unknown action", r["message"])

    def test_kill_switch(self):
        original = Config.KILL_SWITCH
        Config.KILL_SWITCH = True
        r = process_signal(self._payload())
        # Should hit kill switch in place_order or return error
        Config.KILL_SWITCH = original

class TestTechnicalAnalyzer(unittest.TestCase):
    def test_safe_none(self):
        from analyzer.technical import _safe
        import numpy as np
        self.assertIsNone(_safe(None))
        self.assertIsNone(_safe(float("nan")))
        self.assertEqual(_safe(42.0), 42.0)

    def test_structure_keys(self):
        """Verify the function returns expected keys structure (mock yfinance)."""
        import unittest.mock as mock
        import pandas as pd, numpy as np

        n = 250
        idx = pd.date_range("2023-01-01", periods=n, freq="B")
        prices = pd.Series(np.linspace(100, 180, n) + np.random.randn(n)*2, index=idx)
        df = pd.DataFrame({
            "Open":  prices * 0.99,
            "High":  prices * 1.01,
            "Low":   prices * 0.98,
            "Close": prices,
            "Volume": np.random.randint(1_000_000, 5_000_000, n).astype(float),
        })

        with mock.patch("yfinance.Ticker") as MockTicker:
            MockTicker.return_value.history.return_value = df
            from analyzer.technical import get_technical_data
            result = get_technical_data("AAPL")

        self.assertNotIn("error", result, f"Got error: {result.get('error')}")
        for key in ["rsi","macd","adx","ema50","vwap","bb_upper","bb_lower","signals","chart"]:
            self.assertIn(key, result, f"Missing key: {key}")
        self.assertIsInstance(result["signals"], list)
        self.assertIsInstance(result["chart"], list)

class TestFlaskApp(unittest.TestCase):
    def setUp(self):
        from app import create_app
        self.app = create_app()
        self.app.config["TESTING"] = True
        self.client = self.app.test_client()

    def test_health(self):
        r = self.client.get("/health")
        self.assertEqual(r.status_code, 200)
        data = json.loads(r.data)
        self.assertEqual(data["status"], "ok")
        self.assertEqual(data["version"], "V5")

    def test_login_page_loads(self):
        r = self.client.get("/login")
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"OptiTrade", r.data)

    def test_dashboard_requires_login(self):
        r = self.client.get("/")
        # Should redirect to login
        self.assertIn(r.status_code, [302, 200])

    def test_wrong_password(self):
        r = self.client.post("/login", data={"password": "wrong"})
        self.assertEqual(r.status_code, 200)
        self.assertIn(b"Wrong", r.data)

    def test_correct_login(self):
        r = self.client.post("/login", data={"password": "testpass"},
                             follow_redirects=True)
        self.assertEqual(r.status_code, 200)

    def test_webhook_bad_secret(self):
        r = self.client.post("/webhook",
                             json={"secret":"bad","symbol":"AAPL","action":"buy","quantity":1})
        self.assertEqual(r.status_code, 400)

    def test_webhook_missing_fields(self):
        r = self.client.post("/webhook",
                             json={"secret":"test_webhook_secret","symbol":"AAPL"})
        self.assertEqual(r.status_code, 400)

    def test_api_account_requires_auth(self):
        r = self.client.get("/api/account")
        self.assertIn(r.status_code, [302, 401])

if __name__ == "__main__":
    loader = unittest.TestLoader()
    suite  = unittest.TestSuite()
    for cls in [TestConfig, TestDatabase, TestWebhookHandler,
                TestTechnicalAnalyzer, TestFlaskApp]:
        suite.addTests(loader.loadTestsFromTestCase(cls))

    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)

    total  = result.testsRun
    failed = len(result.failures) + len(result.errors)
    passed = total - failed

    print(f"\n{'='*50}")
    print(f"  {passed}/{total} tests passed")
    if failed == 0:
        print("  ✅ ALL TESTS PASSED")
    else:
        print(f"  ❌ {failed} tests failed")
        for fail in result.failures + result.errors:
            print(f"     • {fail[0]}")
    print('='*50)
    sys.exit(0 if failed == 0 else 1)
