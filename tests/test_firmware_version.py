"""The firmware version, promoted from a diagnostics-only probe to a real feature.

Confirmed on a real S07: ota/current-version returns {"prettyVersion": "..."}.
Used for the device's sw_version - the "Firmware: X.X.X" line on the Device
info card - closing the gap noted since 0.4.5 that the OTA sensor carries no
explicit version number.
"""

from __future__ import annotations

import asyncio

from custom_components.deepal.api import DeepalClient


def make_client(response):
    client = object.__new__(DeepalClient)

    async def fake_post(path, payload=None, **kwargs):
        return response

    client._post = fake_post
    return client


class TestOtaCurrentVersion:
    def test_returns_the_pretty_version(self):
        client = make_client({"prettyVersion": "Deepal OS 2.5.2.1"})
        assert asyncio.run(client.ota_current_version("123")) == "Deepal OS 2.5.2.1"

    def test_none_when_the_response_is_not_a_dict(self):
        client = make_client(None)
        assert asyncio.run(client.ota_current_version("123")) is None
