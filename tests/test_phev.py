"""PHEV and range extender (EREV): REST fuel, and the S05 PHEV's current ceiling."""

from __future__ import annotations

from custom_components.deepal.api import _mqtt_condition_from_params, _rest_fuel, is_phev_model_code

# Shape from Sunek0/ha-deepal-alternative and danperks/ha-deepal (real S05 PHEV).
REST_FUEL = {
    "leftPercent": 53,
    "leftVolume": 27.0,
    "tankVolume": 51.0,
    "fuelNedcRemainingMileage": 410,
    "fuelWltcRemainingMileage": 380,
    "temperature": 24,
}


def test_rest_fuel_maps_onto_the_live_fuel_fields():
    assert _rest_fuel(REST_FUEL) == {
        "levelPercent": 53,
        "volumeL": 27.0,
        "remainingRangeKm": 380,  # WLTP preferred
        "tankCapacityL": 51.0,
    }


def test_a_bev_gets_no_fuel():
    assert _rest_fuel(None) == {}
    assert _rest_fuel({}) == {}
    assert _rest_fuel({"leftPercent": 0, "leftVolume": 0, "tankVolume": None}) == {}


def test_phev_model_codes():
    assert is_phev_model_code("SC6460AAAA7HEV")
    assert not is_phev_model_code("SC6471EAHBEV")  # an S07 BEV
    assert not is_phev_model_code(None)


def test_s05_phev_drops_a_400_a_glitch_but_a_bev_keeps_it():
    report = {"ChrgSts": 3, "BattACChrgInCurr": 400, "BattDCChrgInCurr": 0}
    assert _mqtt_condition_from_params(report, model_code="SC6460AAAA7HEV")["charge"]["acChargeCurrent"] is None
    assert _mqtt_condition_from_params(report, model_code="SC6460AAAA7BEV")["charge"]["acChargeCurrent"] == 400
    real = {"ChrgSts": 3, "BattACChrgInCurr": 200, "BattDCChrgInCurr": 0}
    assert _mqtt_condition_from_params(real, model_code="SC6460AAAA7HEV")["charge"]["acChargeCurrent"] == 200
