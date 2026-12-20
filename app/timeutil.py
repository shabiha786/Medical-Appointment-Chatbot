"""Time helpers. Clinic time is interpreted in India (IST)."""
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def now_ist() -> datetime:
    """Return the current IST time as a naive datetime, the format stored in the database."""
    return datetime.now(IST).replace(tzinfo=None)


def fmt_dt(dt: datetime) -> str:
    return dt.strftime("%a, %d %b %Y, %I:%M %p")
