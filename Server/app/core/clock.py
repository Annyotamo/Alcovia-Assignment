"""Anchored application clock and timezone-safe date/datetime utilities."""

from __future__ import annotations

import json
import re
from datetime import date, datetime, timezone
from functools import lru_cache
from pathlib import Path
from zoneinfo import ZoneInfo

from app.core.config import get_settings

_ISO_DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
_DMY_DATE_RE = re.compile(r"^(\d{2})/(\d{2})/(\d{4})$")


class MissingTimezoneError(ValueError):
    """Raised when a datetime string omits an explicit UTC/offset timezone."""


@lru_cache(maxsize=4)
def _load_meta(meta_path: str) -> tuple[datetime, ZoneInfo]:
    """Load anchored 'now' and timezone from meta.json."""
    payload = json.loads(Path(meta_path).read_text(encoding="utf-8"))
    tz_name = payload.get("timezone", "Asia/Kolkata")
    tz = ZoneInfo(tz_name)
    now_dt = parse_iso_datetime(payload["now"]).astimezone(tz)
    return now_dt, tz


def get_timezone() -> ZoneInfo:
    """Return the configured program timezone (Asia/Kolkata)."""
    meta_path = get_settings().data_dir / "meta.json"
    _, tz = _load_meta(str(meta_path))
    return tz


def get_now() -> datetime:
    """Return the anchored current datetime from meta.json (never system clock)."""
    meta_path = get_settings().data_dir / "meta.json"
    now_dt, _ = _load_meta(str(meta_path))
    return now_dt


def ensure_aware(dt: datetime) -> datetime:
    """Reject naive datetimes so timezone bugs fail fast."""
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise ValueError("Naive datetime is not allowed; timezone offset is required.")
    return dt


def to_ist(dt: datetime) -> datetime:
    """Convert an aware datetime to the anchored program timezone (IST)."""
    return ensure_aware(dt).astimezone(get_timezone())


def to_utc(dt: datetime) -> datetime:
    """Convert an aware datetime to UTC."""
    return ensure_aware(dt).astimezone(timezone.utc)


def format_ist(dt: datetime) -> str:
    """Format an aware datetime as an ISO-8601 string in IST (+05:30)."""
    return to_ist(dt).isoformat(timespec="seconds")


def parse_iso_datetime(value: str) -> datetime:
    """Parse an ISO-8601 datetime string requiring both time and timezone offset."""
    if not isinstance(value, str):
        raise ValueError("Datetime value must be a string.")
    cleaned = value.strip()
    if not cleaned or ("T" not in cleaned and "t" not in cleaned and " " not in cleaned):
        raise ValueError("Datetime must include both date and time components in ISO-8601 format.")
    if cleaned.endswith(("Z", "z")):
        cleaned = cleaned[:-1] + "+00:00"
    dt = datetime.fromisoformat(cleaned)
    if dt.tzinfo is None or dt.utcoffset() is None:
        raise MissingTimezoneError(
            "Datetime must include an explicit timezone offset (for example, +05:30 or Z)."
        )
    return dt


def parse_iso_date(value: str) -> date:
    """Strictly parse a YYYY-MM-DD date string."""
    if not isinstance(value, str):
        raise ValueError("Date value must be a string in YYYY-MM-DD format.")
    cleaned = value.strip()
    if not _ISO_DATE_RE.match(cleaned):
        raise ValueError(f"Invalid date '{value}'. Expected strict YYYY-MM-DD format.")
    return date.fromisoformat(cleaned)


def parse_seed_date(value: str) -> date:
    """Parse YYYY-MM-DD or legacy DD/MM/YYYY dates found in raw seed files."""
    cleaned = value.strip()
    if _ISO_DATE_RE.match(cleaned):
        return date.fromisoformat(cleaned)
    dmy = _DMY_DATE_RE.match(cleaned)
    if dmy:
        day, month, year = int(dmy.group(1)), int(dmy.group(2)), int(dmy.group(3))
        return date(year, month, day)
    raise ValueError(f"Unrecognized seed date format: '{value}'.")
