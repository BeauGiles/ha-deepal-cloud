"""Engineering-menu code generator, checked against safeboxever/deepal_engineer_code."""

from __future__ import annotations

from datetime import date, datetime, timezone

import pytest

from custom_components.deepal.engineering_code import (
    china_today,
    codes_for_day,
    engineering_codes,
    vin_suffix,
)


@pytest.mark.parametrize(
    ("day", "code", "alternatives"),
    [
        (date(2026, 12, 16), "10ad8110", ["35610ad8", "5610ad81", "610ad811", "0ad81103"]),
        (date(2026, 12, 31), "feded6fb", ["44cfeded", "4cfeded6", "cfeded6f", "eded6fb4"]),
        # Day 1: offset -2 would start before the hash, so it is dropped.
        (date(2026, 1, 1), "6d53078a", ["966d5307", "66d53078", "d53078a1"]),
    ],
)
def test_matches_reference_implementation(day, code, alternatives):
    result = codes_for_day("3506", day)
    assert result == {"date": day.isoformat(), "code": code, "alternatives": alternatives}


def test_full_vin_uses_last_four():
    assert vin_suffix(" lvrhdaef1rn123506 ") == "3506"
    result = engineering_codes("LVRHDAEF1RN123506", date(2026, 12, 31))
    assert result["vin_last4"] == "3506"
    assert result["today"]["code"] == "feded6fb"
    assert result["tomorrow"]["date"] == "2027-01-01"


def test_short_vin_rejected():
    with pytest.raises(ValueError):
        vin_suffix("123")


def test_china_today_crosses_midnight_before_utc():
    # 17:00 UTC on 16 Dec is 01:00 on 17 Dec in China.
    assert china_today(datetime(2026, 12, 16, 17, tzinfo=timezone.utc)) == date(2026, 12, 17)
