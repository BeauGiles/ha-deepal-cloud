"""Beta8: S05 dashboard warning lights and the code rate-limit message."""

from __future__ import annotations

import pytest

from custom_components.deepal import binary_sensor as bs
from custom_components.deepal.api import _mqtt_condition_from_params, drop_stale_warning_lights


def _desc(key):
    return next(d for d in bs.BINARY_SENSORS if d.key == key)


class TestWarningLights:
    def test_bits_are_mapped(self):
        condition = _mqtt_condition_from_params({"brakeLightStatus": 1, "tpmsLightStatus": 0, "powerStatusFeedBack": 2})
        assert condition["warningLights"]["brake"] == 1
        assert condition["warningLights"]["tpms"] == 0

    @pytest.mark.parametrize(("bit", "power", "expected"), [(0, 0, False), (0, 2, False), (1, 2, True), (1, 0, None), (1, 3, None), (1, None, None)])
    def test_lit_only_counts_while_ready(self, bit, power, expected):
        data = {"warningLights": {"brake": bit}, "vehicleStatus": {"powerStatus": power}}
        assert _desc("warning_brake").value_fn(data) is expected

    def test_airbag_reads_the_rest_register(self):
        data = {"vehicleStatus": {"powerStatus": 2, "airBagSysStatus": 0}, "warningLights": {}}
        assert _desc("warning_airbag").value_fn(data) is False
        data["vehicleStatus"]["airBagSysStatus"] = 4
        assert _desc("warning_airbag").value_fn(data) is True

    def test_phev_coolant_light_is_never_created(self):
        phev = {"condition": {"warningLights": {"coolantTemperature": 1}, "fuel": {"levelPercent": 60}}}
        bev = {"condition": {"warningLights": {"coolantTemperature": 0}}}
        supported = bs._binary_supported(_desc("warning_coolant_temperature"))
        assert supported(phev) is False
        assert supported(bev) is True

    def test_created_while_unknown(self):
        asleep = {"condition": {"warningLights": {"brake": 1}, "vehicleStatus": {"powerStatus": 0}}}
        assert bs._binary_supported(_desc("warning_brake"))(asleep) is True

    def test_a_light_must_stay_lit_for_a_minute(self, monkeypatch):
        sensor = object.__new__(bs.DeepalBinarySensor)
        sensor.entity_description = _desc("warning_brake")
        sensor._fault_since = None
        now = [1000.0]
        monkeypatch.setattr(bs.time, "monotonic", lambda: now[0])
        assert sensor._settled(True) is False
        now[0] += 61
        assert sensor._settled(True) is True
        assert sensor._settled(None) is None


class TestStaleBits:
    def test_bits_from_the_wake_self_test_are_dropped_on_ready(self):
        accumulated = {"powerStatusFeedBack": 0, "brakeLightStatus": 1, "absLightStatus": 1, "soc": 80}
        drop_stale_warning_lights(accumulated, {"powerStatusFeedBack": 2, "absLightStatus": 0})
        assert "brakeLightStatus" not in accumulated
        assert accumulated["soc"] == 80

    def test_nothing_is_dropped_while_already_ready(self):
        accumulated = {"powerStatusFeedBack": 2, "brakeLightStatus": 1}
        drop_stale_warning_lights(accumulated, {"powerStatusFeedBack": 2})
        assert accumulated["brakeLightStatus"] == 1


def test_too_many_attempts_is_a_rate_limit():
    from custom_components.deepal.api import RATE_LIMIT_CODES

    assert "CAC_1_1_01_051" in RATE_LIMIT_CODES


class TestPasswordLogin:
    def _client(self):
        from custom_components.deepal.api import DeepalClient

        client = object.__new__(DeepalClient)
        client.sent = []
        client.encrypt_request_value = lambda value: f"enc({value})"

        async def fake_post(path, payload=None, **kwargs):
            client.sent.append((path, payload, kwargs))
            return {"token": "T", "refreshToken": "R", "cacToken": "C"}

        client._post = fake_post
        return client

    def test_email_uses_the_email_route(self):
        import asyncio

        client = self._client()
        asyncio.run(client.login_by_password(account="a@example.com", password="pw", sales_country="AU", pub_key="P"))
        path, body, kwargs = client.sent[0]
        assert path.endswith("/login/email-pass-in")
        assert body == {"email": "enc(a@example.com)", "password": "enc(pw)", "salesCountry": "AU", "pubKey": "P"}
        assert kwargs == {"include_auth": False}
        assert client.tokens.access_token == "T"

    def test_mobile_uses_the_mobile_route(self):
        import asyncio

        client = self._client()
        asyncio.run(client.login_by_password(account="400000000", password="pw", sales_country="AU", pub_key="P", country_code="61"))
        path, body, _ = client.sent[0]
        assert path.endswith("/login/login-by-pwd")
        assert body["countryCode"] == "61" and body["mobile"] == "enc(400000000)"

    def test_the_password_is_redacted_in_logs(self):
        from custom_components.deepal.api import _redact_for_log

        assert _redact_for_log({"password": "secret"})["password"] != "secret"


class TestBeta10LiveCharging:
    # Olive's live push while AC charging, 2026-12-11 (location left out).
    PUSH = {
        "soc": 67, "socDsp": 67, "chargeSoc": 90, "chargDeltMins": 98, "obcChrgInpAcI": 20.7,
        "totalCurrent": -12.5, "totalVoltage": 373.5, "vehicleTemperature": 27, "innerHumidity": 22,
        "airConditioningSetTemperature": 18, "chargeStatus": 1, "acChargeGunConnectionState": 1,
        "powerStatusFeedBack": 0, "environmentalTemp": 155,
    }

    def _overlay(self, push=None):
        from custom_components.deepal.api import _tlv_condition_overlay

        return _tlv_condition_overlay(dict(push or self.PUSH))

    def test_charge_values(self):
        charge = self._overlay()["charge"]
        assert charge == {"soc": 67, "maxSocPercent": 90, "remainChargeTime": 98, "acChargeCurrent": 20.7, "dcChargeCurrent": -12.5, "chargeConStatus": 3}

    def test_state_of_charge_and_cabin(self):
        overlay = self._overlay()
        assert overlay["vehicleStatus"]["soc"] == 67
        assert overlay["hvac"]["insideTemp"] == 270
        assert overlay["hvac"]["insideHumidity"] == 22
        assert overlay["hvac"]["remoteTemp"] == 180

    def test_no_estimate_minutes_are_unknown(self):
        assert "remainChargeTime" not in self._overlay({"chargDeltMins": 8191}).get("charge", {})
        assert "remainChargeTime" not in self._overlay({"chargDeltMins": 0}).get("charge", {})

    def test_encodings_that_differ_stay_unmapped(self):
        from custom_components.deepal.api import tlv_unmapped_attributes

        attrs = tlv_unmapped_attributes(dict(self.PUSH))
        assert set(attrs) == {"chargeStatus", "acChargeGunConnectionState", "totalVoltage", "environmentalTemp"}

    @pytest.mark.parametrize(("value", "expected"), [(0, 0), (1, 1), (3, None), (2, None)])
    def test_s07_lights_only_count_1_as_lit(self, value, expected):
        lights = self._overlay({"brakeLightStatus": value}).get("warningLights", {})
        assert lights.get("brake") == expected

    def test_s07_light_raw_values_stay_visible(self):
        from custom_components.deepal.api import tlv_unmapped_attributes

        assert tlv_unmapped_attributes({"brakeLightStatus": 3}) == {"brakeLightStatus": 3}
