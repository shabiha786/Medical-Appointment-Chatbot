"""Time helpers. Clinic ka time India (IST) maana gaya hai."""
from datetime import datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def now_ist() -> datetime:
    """Current IST time (naive datetime, DB mein yahi store hota hai)."""
    return datetime.now(IST).replace(tzinfo=None)


def fmt_dt(dt: datetime) -> str:
    return dt.strftime("%a, %d %b %Y, %I:%M %p")
