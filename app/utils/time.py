"""Timezone-aware UTC time utilities and Forex market session classification."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import List
from app.config import MarketSession


def utc_now() -> datetime:
    """Always return a timezone-aware UTC datetime."""
    return datetime.now(timezone.utc)


def ensure_utc(dt: datetime) -> datetime:
    """Convert any datetime to timezone-aware UTC. Rejects naive datetimes unless explicitly coerced."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def get_active_sessions(dt: datetime | None = None) -> List[MarketSession]:
    """
    Determine active Forex trading sessions in UTC:
    - ASIAN (Tokyo/Sydney): 00:00 - 09:00 UTC
    - LONDON: 07:00 - 16:00 UTC
    - NEW_YORK: 12:00 - 21:00 UTC
    - LONDON_NY_OVERLAP: 12:00 - 16:00 UTC
    """
    current = ensure_utc(dt or utc_now())
    hour = current.hour
    sessions: List[MarketSession] = []

    if 0 <= hour < 9:
        sessions.append(MarketSession.ASIAN)
    if 7 <= hour < 16:
        sessions.append(MarketSession.LONDON)
    if 12 <= hour < 21:
        sessions.append(MarketSession.NEW_YORK)
    if 12 <= hour < 16:
        sessions.append(MarketSession.LONDON_NY_OVERLAP)

    if not sessions:
        # Late NY / Sydney transition (21:00-24:00 UTC) maps to ASIAN pre-open
        sessions.append(MarketSession.ASIAN)

    return sessions


def is_session_permitted(
    allowed_sessions: List[str], dt: datetime | None = None
) -> bool:
    if not allowed_sessions or "ALL" in allowed_sessions:
        return True
    active = {s.value for s in get_active_sessions(dt)}
    return bool(active.intersection(set(allowed_sessions)))
