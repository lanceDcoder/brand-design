"""Structured category-separated logging with credential redaction."""
from __future__ import annotations

import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

LOG_CATEGORIES = {
    "application",
    "trading",
    "risk",
    "execution",
    "MT5",
    "database",
    "security",
    "audit",
}

SENSITIVE_KEYS = {"password", "secret", "token", "api_key", "credentials", "mt5_password"}
SENSITIVE_PATTERN = re.compile(r"(password|secret|token|api_key)\s*[=:]\s*\S+", re.IGNORECASE)


def redact_sensitive(value: Any) -> Any:
    if isinstance(value, str):
        return SENSITIVE_PATTERN.sub(r"\1=[REDACTED]", value)
    if isinstance(value, dict):
        return {
            k: "[REDACTED]" if k.lower() in SENSITIVE_KEYS else redact_sensitive(v)
            for k, v in value.items()
        }
    return value


class StructuredLogStore:
    """In-memory and standard logger bridge for auditable structured logs."""

    def __init__(self) -> None:
        self.entries: List[Dict[str, Any]] = []
        self._logger = logging.getLogger("forex_platform")
        if not self._logger.handlers:
            handler = logging.StreamHandler()
            formatter = logging.Formatter("[%(asctime)s] [%(levelname)s] %(message)s")
            handler.setFormatter(formatter)
            self._logger.addHandler(handler)
            self._logger.setLevel(logging.INFO)

    def log(
        self,
        category: str,
        severity: str,
        subsystem: str,
        action: str,
        details: Optional[Dict[str, Any]] = None,
        bot_id: Optional[str] = None,
        strategy: Optional[str] = None,
        environment: str = "DEMO",
        traceback_str: Optional[str] = None,
    ) -> Dict[str, Any]:
        cat = category if category in LOG_CATEGORIES else "application"
        safe_details = redact_sensitive(details or {})
        safe_action = redact_sensitive(action)
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "category": cat,
            "severity": severity.upper(),
            "subsystem": subsystem,
            "action": safe_action,
            "bot_id": bot_id,
            "strategy": strategy,
            "environment": environment,
            "details": safe_details,
            "traceback": redact_sensitive(traceback_str) if traceback_str else None,
        }
        self.entries.append(entry)
        return entry

    def get_logs(self, category: Optional[str] = None, limit: int = 100) -> List[Dict[str, Any]]:
        filtered = (
            [e for e in self.entries if e["category"] == category]
            if category
            else list(self.entries)
        )
        return list(reversed(filtered[-limit:]))


log_store = StructuredLogStore()
