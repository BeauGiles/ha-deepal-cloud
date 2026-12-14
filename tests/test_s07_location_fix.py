"""A no-fix live push must not wipe the last known S07 position.

Since 2026-12-14 the AU S07 sends lat/lng 0 with satNum 0 when it has no GPS
fix. The live overlay used to map that straight through, and the deep merge
overwrote the previous good locationGeo with 0,0, which the tracker reads as
unknown. The overlay now omits locationGeo on a no-fix push so the merge keeps
the last position.
"""

from __future__ import annotations

from custom_components.deepal.api import _tlv_condition_overlay, merge_condition

GOOD_FIX = {"lat": -33.8688, "lng": 151.2093, "alti": 25.0, "heading": 90, "satNum": 11, "gpsTime": "2026-12-14 09:00:00"}
NO_FIX = {"lat": 0, "lng": 0, "alti": 0, "heading": 0, "satNum": 0, "gpsTime": "2026-12-14 10:00:00"}


class TestLocationOnPush:
    def test_a_real_fix_is_mapped(self):
        overlay = _tlv_condition_overlay(dict(GOOD_FIX))
        assert overlay["locationGeo"]["lat"] == -33.8688
        assert overlay["locationGeo"]["lng"] == 151.2093
        assert overlay["locationGeo"]["satNum"] == 11

    def test_a_no_fix_push_omits_location_entirely(self):
        overlay = _tlv_condition_overlay(dict(NO_FIX))
        assert "locationGeo" not in overlay

    def test_a_push_with_no_location_keys_omits_it(self):
        overlay = _tlv_condition_overlay({"remainedPowerMile": 300})
        assert "locationGeo" not in overlay

    def test_a_partial_fix_is_still_kept(self):
        # Only both coordinates being 0/absent counts as no fix; a 0 longitude
        # with a real latitude is a legitimate position and is mapped.
        overlay = _tlv_condition_overlay({"lat": -33.8, "lng": 0, "satNum": 6})
        assert overlay["locationGeo"]["lat"] == -33.8


class TestMergeKeepsLastPosition:
    def test_a_no_fix_push_keeps_the_previous_position(self):
        base = merge_condition({}, _tlv_condition_overlay(dict(GOOD_FIX)))
        merged = merge_condition(base, _tlv_condition_overlay(dict(NO_FIX)))
        assert merged["locationGeo"]["lat"] == -33.8688
        assert merged["locationGeo"]["lng"] == 151.2093

    def test_a_later_real_fix_updates_the_position(self):
        base = merge_condition({}, _tlv_condition_overlay(dict(GOOD_FIX)))
        later = {**GOOD_FIX, "lat": -34.0, "lng": 150.0}
        merged = merge_condition(base, _tlv_condition_overlay(later))
        assert merged["locationGeo"]["lat"] == -34.0
        assert merged["locationGeo"]["lng"] == 150.0
