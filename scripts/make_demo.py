"""Write clearly-labelled FAKE events (relative to today) so the website can be
tested before an API key is set up. The first real update removes them.

  python scripts/make_demo.py
"""
from datetime import timedelta

from common import EVENTS_FILE, META_FILE, iso, load_settings, now_myt, save_json
from estimate_end_time import apply_estimates

DEMO = [
    # (days from today, venue, category, name, start, official end, extra)
    (0, "national-stadium", "concert", "【示范】大型演唱会（测试资料）", "20:00", None, {"sold_out": True}),
    (1, "unifi-arena", "concert", "【示范】室内演唱会（测试资料）", "20:30", "23:45", {}),
    (3, "national-stadium", "football", "【示范】足球赛（测试资料）", "21:00", None, {"is_knockout": True}),
    (5, "unifi-arena", "sports", "【示范】羽球赛（测试资料）", None, None, {"door_time": "18:00"}),
    (9, "unifi-arena", "concert", "【示范】已取消演唱会（测试资料）", "20:00", None, {"status": "cancelled"}),
]


def main():
    settings, now = load_settings(), now_myt()
    events = []
    for days, venue, cat, name, start, end, extra in DEMO:
        d = (now + timedelta(days=days)).date().isoformat()
        ev = {
            "id": f"demo-{d}-{venue}", "demo": True, "name": name, "name_zh": None,
            "category": cat, "venue_id": venue, "date": d,
            "door_time": None, "start_time": start, "end_time": end,
            "status": "scheduled", "sold_out": None, "expected_attendance": None,
            "is_knockout": None, "notes_zh": None,
            "source_url": "https://example.com/", "extra_sources": [],
            "verification": "demo", "first_seen": iso(now), "last_verified": iso(now),
        }
        ev.update(extra)
        events.append(apply_estimates(ev, settings))
    save_json(EVENTS_FILE, events)
    save_json(META_FILE, {"last_success": iso(now), "last_mode": "demo", "last_error": None,
                          "event_count": len(events)})
    print(f"wrote {len(events)} demo events")


if __name__ == "__main__":
    main()
