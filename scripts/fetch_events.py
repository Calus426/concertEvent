"""Find upcoming events at Bukit Jalil with Claude + web search, verify, publish.

Usage:
  python scripts/fetch_events.py                 # full discovery (next 180 days)
  python scripts/fetch_events.py --mode recheck  # only today + tomorrow, cheaper
  python scripts/fetch_events.py --dry-run       # do everything but don't write files

Needs ANTHROPIC_API_KEY in the environment (GitHub Actions secret in production).
If anything fails, the existing data/events.json is left untouched.
"""
import argparse
import json
import sys
import time
from datetime import timedelta

import anthropic
import requests

from common import (EVENTS_FILE, LOG_FILE, META_FILE, PENDING_FILE, iso, load_json, load_settings,
                    load_venues, now_myt, save_json)
from estimate_end_time import apply_estimates
from merge_events import merge
from validate_events import check_candidate, check_published, find_image, verify_sources

EVENT_SCHEMA = {
    "type": "object",
    "properties": {
        "events": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "name": {"type": "string"},
                    "name_zh": {"type": ["string", "null"]},
                    "category": {"type": "string",
                                 "enum": ["concert", "festival", "football", "sports", "exhibition", "other"]},
                    "venue_id": {"type": "string", "enum": ["national-stadium", "unifi-arena"]},
                    "date": {"type": "string"},
                    "door_time": {"type": ["string", "null"]},
                    "start_time": {"type": ["string", "null"]},
                    "end_time": {"type": ["string", "null"]},
                    "status": {"type": "string", "enum": ["scheduled", "postponed", "cancelled"]},
                    "sold_out": {"type": ["boolean", "null"]},
                    "expected_attendance": {"type": ["integer", "null"]},
                    "is_knockout": {"type": ["boolean", "null"]},
                    "notes_zh": {"type": ["string", "null"]},
                    "source_urls": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["name", "name_zh", "category", "venue_id", "date", "door_time",
                             "start_time", "end_time", "status", "sold_out",
                             "expected_attendance", "is_knockout", "notes_zh", "source_urls"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["events"],
    "additionalProperties": False,
}

SYSTEM = """You research public events in Kuala Lumpur, Malaysia for a taxi driver who wants to know when crowds arrive and leave.

Venues (search every name; many sites still use the old names):
- venue_id "national-stadium": TM National Stadium = National Stadium Bukit Jalil = Stadium Nasional Bukit Jalil.
- venue_id "unifi-arena": Unifi Arena = Axiata Arena = Putra Indoor Stadium (Bukit Jalil). It is next to the stadium.
Ignore other venues, including Stadium Merdeka, MITEC and others in the KL Sports City area.

Useful sources: Perbadanan Stadium Malaysia / KL Sports City announcements, Live Nation Malaysia, Star Planet, IME Productions, PR Worldwide, Go Live Asia, Ticket2U, BookMyShow Malaysia, MyTickets, AirAsia/Hitman ticketing, Football Association of Malaysia, Malaysian news sites (The Star, NST, Malay Mail, Sin Chew, China Press).

Rules:
- Report only events you found on a web page in this session. Never guess or fill in from memory.
- One record per performance date. A two-night concert is two records.
- start_time is when the show or match starts (24h "HH:MM", Malaysia time). Do not use ticket-sale times. If only the gate/door time is published, put it in door_time and leave start_time null.
- end_time only if officially published, else null. Any value you could not find is null.
- name: the official event name as published. name_zh: only an official Chinese name used by the organiser or Chinese-language media; otherwise null. Never translate artist names yourself.
- notes_zh: one short Simplified Chinese note only when useful (e.g. "门票已售罄", "改期至3月5日"), else null.
- expected_attendance: only if a source states a number; else null.
- is_knockout: true for football knockout/final matches that can go to extra time; else null.
- status: "cancelled" or "postponed" only when a source says so.
- source_urls: 1-4 URLs of pages that themselves state BOTH this date and this venue, most official first. Best: the event's own ticketing page (e.g. my.bookmyshow.com/events/..., ticket2u.com.my/event/..., livenation.asia) or a news article about this show. Our program opens every URL and rejects the event if the page does not show the venue and date. Do not use artist tour-list pages, aggregators that only list a city (e.g. eventworld, songkick performer pages), search pages or home pages.
- If you only find a hint (e.g. "Kuala Lumpur, 2027") without a page confirming date and venue, keep searching for the confirming page; if none is found, leave the event out.
- Include big sports events (football matches, badminton, etc.) and large exhibitions as well as concerts."""


def build_prompt(mode: str, today, lookahead: int, known: list, pending: list | None = None) -> str:
    end = today + timedelta(days=lookahead)
    if mode == "recheck":
        scope = (f"Today is {today.isoformat()} ({today.strftime('%A')}) in Malaysia. "
                 f"Check events at the two venues on {today.isoformat()} and "
                 f"{(today + timedelta(days=1)).isoformat()} only: confirm start times, any newly "
                 "published end times, and cancellations. Also report any event on these two days "
                 "that is missing from the list below.")
    else:
        scope = (f"Today is {today.isoformat()} ({today.strftime('%A')}) in Malaysia. "
                 f"Find every announced event at the two venues from {today.isoformat()} to "
                 f"{end.isoformat()}. Also re-check the known events below for changed times, "
                 "postponements or cancellations, and report them again with current details.")
    known_txt = json.dumps(known, ensure_ascii=False) if known else "[]"
    prompt = f"{scope}\n\nKnown events already in our list:\n{known_txt}\n"
    if pending:
        prompt += ("\nUnconfirmed events from the last search (our program could not confirm them on the "
                   "pages given). For each, look for the event's own ticketing page or a news article that "
                   "states the date and venue, and report it with that URL if found:\n"
                   + json.dumps(pending, ensure_ascii=False) + "\n")
    return prompt + "\nReturn the result as JSON."


def ask_claude(settings: dict, prompt: str, mode: str) -> list:
    ai = settings["ai"]
    searches = ai["max_web_searches"] if mode == "discover" else max(3, ai["max_web_searches"] // 3)
    fetches = ai["max_web_fetches"] if mode == "discover" else max(3, ai["max_web_fetches"] // 3)
    client = anthropic.Anthropic(max_retries=3, timeout=900)
    tools = [
        {"type": "web_search_20260318", "name": "web_search", "max_uses": searches,
         "user_location": {"type": "approximate", "country": "MY", "city": "Kuala Lumpur",
                           "timezone": "Asia/Kuala_Lumpur"}},
        {"type": "web_fetch_20260318", "name": "web_fetch", "max_uses": fetches},
    ]
    messages = [{"role": "user", "content": prompt}]
    # Server-side refusal fallback exists for Opus/Sonnet/Fable, not for Haiku.
    extra = {} if "haiku" in ai["model"] else {
        "betas": ["server-side-fallback-2026-07-01"], "fallbacks": "default"}

    for _ in range(6):  # resume pause_turn a few times at most
        with client.beta.messages.stream(
            model=ai["model"],
            max_tokens=ai["max_tokens"],
            system=SYSTEM,
            messages=messages,
            tools=tools,
            output_config={"effort": ai["effort"],
                           "format": {"type": "json_schema", "schema": EVENT_SCHEMA}},
            **extra,
        ) as stream:
            response = stream.get_final_message()
        log(f"Claude stop_reason={response.stop_reason} usage={response.usage}")
        if response.stop_reason != "pause_turn":
            break
        messages.append({"role": "assistant", "content": response.content})

    if response.stop_reason != "end_turn":
        raise RuntimeError(f"No usable answer from Claude (stop_reason={response.stop_reason})")
    text = next((b.text for b in reversed(response.content) if b.type == "text"), None)
    if not text:
        raise RuntimeError("Claude returned no text block")
    return json.loads(text)["events"]


def make_fetcher(timeout: int):
    session = requests.Session()
    session.headers["User-Agent"] = ("Mozilla/5.0 (compatible; event-schedule-checker/1.0; "
                                     "personal non-commercial use)")
    cache = {}

    def fetch(url):
        if url in cache:
            return cache[url]
        html = None
        for attempt in range(2):
            try:
                r = session.get(url, timeout=timeout)
                if r.ok and "html" in r.headers.get("content-type", "html"):
                    html = r.text[:2_000_000]
                break
            except requests.RequestException:
                time.sleep(2)
        cache[url] = html
        return html

    return fetch


_log_lines = []


def log(msg: str) -> None:
    line = f"[{now_myt().strftime('%Y-%m-%d %H:%M:%S')}] {msg}"
    print(line, flush=True)
    _log_lines.append(line)


def write_log(entry: dict, dry: bool) -> None:
    if dry:
        return
    history = load_json(LOG_FILE, []) or []
    history.insert(0, entry)
    save_json(LOG_FILE, history[:60])


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["discover", "recheck"], default="discover")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    settings, venues = load_settings(), load_venues()
    now = now_myt()
    today = now.date()
    existing = load_json(EVENTS_FILE, []) or []
    meta = load_json(META_FILE, {}) or {}
    meta["last_attempt"] = iso(now)

    known = [
        {k: e.get(k) for k in ("name", "venue_id", "date", "start_time", "status")}
        for e in existing
        if not e.get("demo") and e["date"] >= today.isoformat()
        and (args.mode == "discover" or e["date"] <= (today + timedelta(days=1)).isoformat())
    ]

    # Events rejected last time get a second chance with a request for better sources.
    pending = [p for p in (load_json(PENDING_FILE, []) or []) if (p.get("date") or "") >= today.isoformat()]

    try:
        raw = ask_claude(settings, build_prompt(args.mode, today, settings["lookahead_days"], known,
                                                pending if args.mode == "discover" else None),
                         args.mode)
    except (anthropic.APIError, RuntimeError, json.JSONDecodeError, KeyError) as e:
        log(f"ERROR: AI search failed, keeping existing data: {e!r}")
        meta["last_error"] = f"{type(e).__name__}: {e}"[:300]
        if not args.dry_run:
            save_json(META_FILE, meta)
        write_log({"time": iso(now), "mode": args.mode, "ok": False, "error": meta["last_error"]},
                  args.dry_run)
        return 1

    log(f"Claude returned {len(raw)} candidate events")
    fetch = make_fetcher(settings["validation"]["request_timeout_seconds"])
    accepted, rejected = [], []
    for c in raw:
        problems = check_candidate(c, venues, today, settings["lookahead_days"])
        if problems:
            rejected.append({"name": c.get("name"), "date": c.get("date"), "why": problems,
                             "urls": c.get("source_urls")})
            continue
        verdict = verify_sources(c, venues[c["venue_id"]], fetch)
        if verdict is None:
            rejected.append({"name": c["name"], "venue_id": c["venue_id"], "date": c["date"],
                             "why": ["source pages do not mention this venue/date"],
                             "urls": c["source_urls"]})
            continue
        c["verification"] = verdict
        c["image_url"] = next((img for u in c["source_urls"][:4]
                               if (html := fetch(u)) and (img := find_image(html, u))), None)
        accepted.append(c)

    for r in rejected:
        log(f"REJECTED {r}")

    merged, changes = merge(existing, accepted, iso(now), today)
    for e in merged:
        apply_estimates(e, settings)

    problems = check_published(merged)
    if problems:
        log(f"ERROR: merged data failed validation, not publishing: {problems}")
        return 1

    for ch in changes:
        log(f"{ch['type'].upper()}: {ch['name']} {ch.get('diff', '')}")

    meta.update({
        "last_success": iso(now),
        "last_mode": args.mode,
        "last_error": None,
        "event_count": sum(1 for e in merged if e["date"] >= today.isoformat()),
    })
    if args.dry_run:
        print(json.dumps(merged, ensure_ascii=False, indent=2))
    else:
        save_json(EVENTS_FILE, merged)
        save_json(META_FILE, meta)
        if args.mode == "discover":
            save_json(PENDING_FILE, [{k: r.get(k) for k in ("name", "venue_id", "date")}
                                     for r in rejected if r.get("venue_id")])
    write_log({"time": iso(now), "mode": args.mode, "ok": True,
               "found": len(raw), "accepted": len(accepted), "rejected": rejected,
               "changes": changes}, args.dry_run)
    log(f"Done: {len(accepted)} accepted, {len(rejected)} rejected, {len(changes)} changes")
    return 0


if __name__ == "__main__":
    sys.exit(main())
