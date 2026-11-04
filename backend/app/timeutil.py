"""Time helpers. Rule: every datetime in the app is timezone-aware UTC.

The database stores naive UTC (SQLite has no timezone support), and
UTCDateTime converts at the boundary so the rest of the code never
sees a naive datetime.
"""
from datetime import datetime, time, timezone

from sqlalchemy.types import DateTime, TypeDecorator


class UTCDateTime(TypeDecorator):
    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value, dialect):
        if value is None:
            return None
        if value.tzinfo is None:
            raise ValueError("Refusing to store a naive datetime; use timezone-aware UTC.")
        return value.astimezone(timezone.utc).replace(tzinfo=None)

    def process_result_value(self, value, dialect):
        if value is None:
            return None
        return value.replace(tzinfo=timezone.utc)


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def friendly_time(t: time) -> str:
    """08:05 -> '8:05 AM' (portable; strftime('%-I') fails on Windows)."""
    hour12 = t.hour % 12 or 12
    suffix = "AM" if t.hour < 12 else "PM"
    return f"{hour12}:{t.minute:02d} {suffix}"
