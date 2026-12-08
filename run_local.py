"""Launch the replacement UI using the existing encrypted demo account."""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

from dotenv import dotenv_values, load_dotenv


ROOT = Path(__file__).resolve().parent
def configure_demo_account() -> None:
    load_dotenv(ROOT / ".env", override=False)
    db_path = Path(os.environ.get("DB_PATH") or (ROOT / "backend" / "deriv_grid_bot.db"))
    if not db_path.is_absolute():
        db_path = (ROOT / db_path).resolve()
    os.environ["DB_PATH"] = str(db_path)
    legacy_env = Path(os.environ.get("LEGACY_ENV_PATH") or (ROOT / "backend" / ".env"))
    legacy = dotenv_values(legacy_env)
    os.environ.setdefault("ACCOUNT_MODE", "demo")
    os.environ.setdefault("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
    os.environ.setdefault("OLLAMA_MODEL", "qwen3:1.7b")
    os.environ.setdefault("OLLAMA_ADVISOR_ENABLED", "true")
    os.environ.setdefault("AI_BRAIN_ENABLED", "true")

    if os.environ.get("ACCOUNT_MODE", "demo").lower() != "demo":
        raise RuntimeError("This replacement launcher is restricted to the demo account.")
    os.environ.setdefault("DERIV_APP_ID", str(legacy.get("DERIV_APP_ID") or ""))
    if os.environ.get("DERIV_API_TOKEN"):
        return

    fernet_key = legacy.get("FERNET_KEY")
    if not fernet_key or not db_path.is_file():
        raise RuntimeError("The existing encrypted demo account was not found in the shared database.")

    with sqlite3.connect(f"file:{db_path}?mode=ro", uri=True) as conn:
        rows = conn.execute(
            """SELECT api_token_encrypted FROM broker_accounts
               WHERE is_active=1 AND account_mode='DEMO'
               ORDER BY id DESC LIMIT 1"""
        ).fetchone()
    if not rows or not rows[0]:
        raise RuntimeError("No active demo credential exists in the shared database.")

    from cryptography.fernet import Fernet

    token = Fernet(str(fernet_key).encode()).decrypt(rows[0].encode()).decode()
    os.environ["DERIV_API_TOKEN"] = token


if __name__ == "__main__":
    configure_demo_account()
    from webapp.server import app

    app.run(
        host="127.0.0.1",
        port=int(os.environ.get("BOT_WEB_PORT", "8000")),
        threaded=True,
        use_reloader=False,
    )
