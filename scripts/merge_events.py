"""Merge freshly found events into the existing list.

Rules:
- Same venue + same date + similar name = same event -> update it.
- Existing events are never deleted because a search missed them.
- A known value is not replaced by null (a search that found less is not news).
- Demo records are dropped as soon as real data arrives.
- Events more than PRUNE_DAYS in the past are removed to keep the file small.
"""
import hashlib
import re
from datetime import date, datetime, timedelta
from difflib import SequenceMatcher

PRUNE_DAYS = 30
UPDATABLE = ["name_zh", "category", "door_time", "start_time", "end_time",
             "status", "sold_out", "expected_attendance", "is_knockout", "notes_zh", "image_url"]
# These may legitimately go back to null/false when the organiser changes plans.
STATUS_FIELDS = {"status"}


def norm(name: str) -> str:
    return re.sub(r"[^a-z0-9\u4e00-\u9fff]+", "", (name or "").lower())


def similar(a: str, b: str) -> bool:
    na, nb = norm(a), norm(b)
    if not na or not nb:
        return False
    if na in nb or nb in na:
        return True
    return SequenceMatcher(None, na, nb).ratio() >= 0.55


def make_id(venue_id: str, date_str: str, name: str) -> str:
    h = hashlib.sha1(norm(name).encode()).hexdigest()[:6]
    return f"{date_str}-{venue_id}-{h}"


def find_match(existing: list, cand: dict):
    same_day = [e for e in existing
                if e["venue_id"] == cand["venue_id"] and e["date"] == cand["date"]]
    for e in same_day:
        if similar(e["name"], cand["name"]):
            return e
    # Only one event that day at that venue and names just written differently.
    if len(same_day) == 1 and (cand.get("start_time") in (None, same_day[0].get("start_time"))):
        return same_day[0]
    return None


def merge(existing: list, candidates: list, now_iso: str, today: date) -> tuple[list, list]:
    """Return (merged_events, change_log)."""
    events = [e for e in existing if not e.get("demo")]
    changes = []

    for c in candidates:
        match = find_match(events, c)
        sources = list(dict.fromkeys(c["source_urls"]))
        if match is None:
            rec = {
                "id": make_id(c["venue_id"], c["date"], c["name"]),
                "name": c["name"].strip(),
                "venue_id": c["venue_id"],
                "date": c["date"],
                **{k: c.get(k) for k in UPDATABLE},
                "source_url": sources[0],
                "extra_sources": sources[1:],
                "verification": c["verification"],
                "first_seen": now_iso,
                "last_verified": now_iso,
            }
            events.append(rec)
            changes.append({"type": "new", "id": rec["id"], "name": rec["name"]})
            continue

        diff = {}
        for k in UPDATABLE:
            new = c.get(k)
            if new is None and k not in STATUS_FIELDS:
                continue
            if new != match.get(k):
                diff[k] = [match.get(k), new]
                match[k] = new
        all_src = list(dict.fromkeys([match["source_url"], *match.get("extra_sources", []), *sources]))
        match["extra_sources"] = all_src[1:10]
        if c["verification"] == "verified":
            match["verification"] = "verified"
        match["last_verified"] = now_iso
        if diff:
            changes.append({"type": "changed", "id": match["id"], "name": match["name"], "diff": diff})

    # Multi-night shows: a night without a poster borrows one from another night.
    posters = {}
    for e in events:
        if e.get("image_url"):
            posters.setdefault((e["venue_id"], norm(e["name"])), e["image_url"])
    for e in events:
        if not e.get("image_url"):
            e["image_url"] = posters.get((e["venue_id"], norm(e["name"])))

    cutoff = today - timedelta(days=PRUNE_DAYS)
    events = [e for e in events
              if datetime.strptime(e["date"], "%Y-%m-%d").date() >= cutoff]
    events.sort(key=lambda e: (e["date"], e.get("start_time") or "99:99", e["venue_id"]))
    return events, changes
