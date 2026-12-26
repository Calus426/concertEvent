"""Estimate when an event ends and when to wait for passengers.

Durations come from config/settings.json and are starting assumptions,
not facts. If the start time is unknown we return no estimate at all.
"""
from datetime import datetime, timedelta

from common import MYT, iso


def _at(date_str: str, hhmm: str) -> datetime:
    d = datetime.strptime(f"{date_str} {hhmm}", "%Y-%m-%d %H:%M")
    return d.replace(tzinfo=MYT)


def duration_key(event: dict) -> str:
    cat = event.get("category") or "other"
    if cat == "concert" and event.get("venue_id") == "national-stadium":
        return "major_concert"
    if cat == "football" and event.get("is_knockout"):
        return "football_knockout"
    return cat


def apply_estimates(event: dict, settings: dict) -> dict:
    """Fill end_earliest / end_latest / pickup_* / end_method on the event (in place)."""
    durations = settings["durations_minutes"]
    pw = settings["pickup_window"]
    date, start, official_end = event["date"], event.get("start_time"), event.get("end_time")

    earliest = latest = None
    method = "unknown"

    if official_end:
        end = _at(date, official_end)
        if start and end <= _at(date, start):
            end += timedelta(days=1)  # e.g. starts 20:00, ends 00:30 next day
        elif not start and end.hour < 6:
            end += timedelta(days=1)
        earliest = latest = end
        method = "official"
    elif start:
        key = duration_key(event)
        d = durations.get(key) or durations["other"]
        s = _at(date, start)
        earliest = s + timedelta(minutes=d["min"])
        latest = s + timedelta(minutes=d["max"])
        method = f"estimate:{key}"

    event["end_earliest"] = iso(earliest)
    event["end_latest"] = iso(latest)
    event["end_method"] = method
    if earliest:
        event["pickup_start"] = iso(earliest - timedelta(minutes=pw["before_earliest_end_minutes"]))
        event["pickup_end"] = iso(latest + timedelta(minutes=pw["after_latest_end_minutes"]))
    else:
        event["pickup_start"] = event["pickup_end"] = None
    return event
