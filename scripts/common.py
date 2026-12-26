"""Shared helpers: paths, Malaysia time, JSON I/O."""
import json
import os
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
EVENTS_FILE = DATA_DIR / "events.json"
META_FILE = DATA_DIR / "meta.json"
VENUES_FILE = DATA_DIR / "venues.json"
SETTINGS_FILE = ROOT / "config" / "settings.json"
LOG_FILE = DATA_DIR / "update_log.json"
PENDING_FILE = DATA_DIR / "pending.json"

# Malaysia has no DST, so a fixed offset is exact and needs no tzdata package.
MYT = timezone(timedelta(hours=8), "MYT")


def now_myt() -> datetime:
    return datetime.now(MYT)


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="minutes") if dt else None


def load_json(path: Path, default=None):
    if not path.exists():
        return default
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data) -> None:
    """Write atomically so a crash never leaves a half-written file."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.remove(tmp)
        raise


def load_settings() -> dict:
    return load_json(SETTINGS_FILE)


def load_venues() -> dict:
    return {v["id"]: v for v in load_json(VENUES_FILE)}
