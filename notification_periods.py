"""Calendar filters for notification history, using the workspace's IST calendar."""
from calendar import monthrange
from datetime import date, datetime, timedelta, timezone

IST = timezone(timedelta(hours=5, minutes=30))


def history_period(period, raw_date, today=None):
    today = today or datetime.now(IST).date()
    period = period if period in {"all", "week", "month"} else "all"
    try:
        anchor = date.fromisoformat(raw_date or "")
        if not 1900 <= anchor.year <= 2100:
            anchor = today
    except (ValueError, TypeError):
        anchor = today
    if period == "week":
        start = anchor - timedelta(days=anchor.weekday())
        end = start + timedelta(days=7)
        previous, following = start - timedelta(days=1), end
        label = f"{start:%d %b %Y} – {end - timedelta(days=1):%d %b %Y}"
    elif period == "month":
        start = anchor.replace(day=1)
        end = start + timedelta(days=monthrange(start.year, start.month)[1])
        previous, following = start - timedelta(days=1), end
        label = start.strftime("%B %Y")
    else:
        start = end = previous = following = None
        label = "All dates"
    return dict(period=period, date=anchor.isoformat(), start=start, end=end,
                previous=previous.isoformat() if previous else None,
                following=following.isoformat() if following else None, label=label)


def in_history_period(timestamp, period):
    if period["start"] is None:
        return True
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        day = dt.astimezone(IST).date()
        return period["start"] <= day < period["end"]
    except (ValueError, TypeError, AttributeError):
        return False


def local_event_date(timestamp):
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST).date().isoformat()
    except (ValueError, TypeError, AttributeError):
        return ""


def local_event_label(timestamp):
    try:
        dt = datetime.fromisoformat(timestamp.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(IST).strftime("%d %b %Y · %I:%M %p IST")
    except (ValueError, TypeError, AttributeError):
        return ""
