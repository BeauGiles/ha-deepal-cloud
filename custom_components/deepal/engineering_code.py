"""Head-unit engineering-menu code generator.

The Changan/Deepal head unit (Deepal S07, Mazda 6e/EZ-6, firmware up to 3.0)
unlocks its engineering menu with a daily code derived from the VIN:

    hash = SHA-256(last 4 VIN characters + MM + DD), as lowercase hex
    code = 8 hex characters of hash starting at index (day + 1)

The neighbouring start offsets (-2, -1, 0, +2) are fallbacks. The date is the
head unit's, which runs on China time. The algorithm is community
reverse-engineered (vladpopovv/deepal-s07-code-generator,
safeboxever/deepal_engineer_code), not official.
"""

from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

CHINA_TZ = ZoneInfo("Asia/Shanghai")
CODE_LENGTH = 8
MAIN_OFFSET = 1
ALT_OFFSETS = (-2, -1, 0, 2)


def china_today(now: datetime | None = None) -> date:
    """Return today's date in China, which is what the head unit uses."""
    return (now or datetime.now(CHINA_TZ)).astimezone(CHINA_TZ).date()


def vin_suffix(vin: str) -> str:
    """Return the last 4 characters of a VIN, upper-cased."""
    cleaned = "".join(vin.split()).upper()
    if len(cleaned) < 4:
        raise ValueError("VIN must have at least 4 characters")
    return cleaned[-4:]


def codes_for_day(vin4: str, day: date) -> dict:
    """Return the main and fallback codes for one date."""
    digest = hashlib.sha256(f"{vin4}{day.month:02d}{day.day:02d}".encode()).hexdigest()

    def _slice(offset: int) -> str | None:
        start = day.day + offset
        if start < 0 or start + CODE_LENGTH > len(digest):
            return None
        return digest[start : start + CODE_LENGTH]

    return {
        "date": day.isoformat(),
        "code": _slice(MAIN_OFFSET),
        "alternatives": [code for offset in ALT_OFFSETS if (code := _slice(offset))],
    }


def engineering_codes(vin: str, day: date | None = None) -> dict:
    """Return codes for the given (or China's current) date and the day after."""
    vin4 = vin_suffix(vin)
    day = day or china_today()
    return {
        "vin_last4": vin4,
        "today": codes_for_day(vin4, day),
        "tomorrow": codes_for_day(vin4, day + timedelta(days=1)),
    }
