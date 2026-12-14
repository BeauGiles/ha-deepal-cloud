"""The bearer-token refresh-and-retry that _post does outside the poll.

APP_1_1_02_004/005 mean the login token has expired. Only the poll used to
refresh it, so commands, the control-PIN check, the test services and the
diagnostics probes failed until the next poll. _post now refreshes once and
retries, and tells the coordinator to persist the new tokens.
"""

from __future__ import annotations

import asyncio

import pytest

from custom_components.deepal.api import DeepalAuthError, DeepalClient, DeepalTokens
from custom_components.deepal.const import DEFAULT_GATEWAY

REFRESH_PATH = "/intl-app-gw/intl-app-auth/api/auth/refresh-token"
EXPIRED = {"success": False, "code": "APP_1_1_02_004", "msg": "Operation failed"}
REFRESH_OK = {"success": True, "data": {"token": "NEW", "refreshToken": "NEWREF", "cacToken": "NEWCAC"}}


class _Resp:
    def __init__(self, body):
        self._body = body
        self.status = 200

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    def raise_for_status(self):
        return None

    async def json(self, content_type=None):
        return self._body


class _Session:
    def __init__(self, responses):
        self._responses = list(responses)
        self.requests: list[dict] = []

    def request(self, method, url, **kwargs):
        self.requests.append({"method": method, "url": url})
        if not self._responses:
            raise AssertionError(f"no scripted response for {method} {url}")
        return _Resp(self._responses.pop(0))


def make_client(responses, *, access="OLD", refresh_token="REFRESH"):
    client = object.__new__(DeepalClient)
    client._session = _Session(responses)
    client.base_url = "https://api.example"
    client.gateway_prefix = DEFAULT_GATEWAY
    client.tokens = DeepalTokens(access, refresh_token)
    client.cac_token = "OLDCAC"
    client.enable_api_logging = False
    client._token_refresh_lock = asyncio.Lock()
    client.on_tokens_refreshed = None
    client._headers = lambda include_auth=True: {"Authorization": client.tokens.access_token or ""}
    return client


def paths(client):
    return [r["url"].removeprefix(client.base_url) for r in client._session.requests]


class TestRefreshAndRetry:
    def test_expired_token_is_refreshed_and_the_request_retried(self):
        saved = []
        client = make_client([EXPIRED, REFRESH_OK, {"success": True, "data": {"ok": 1}}])
        client.on_tokens_refreshed = lambda: saved.append(client.tokens.access_token)

        result = asyncio.run(client._post("/intl-app-gw/probe"))

        assert result == {"ok": 1}
        assert client.tokens.access_token == "NEW"
        assert client.tokens.refresh_token == "NEWREF"
        assert client.cac_token == "NEWCAC"
        # probe (expired) -> refresh-token -> probe (retry)
        assert paths(client) == ["/intl-app-gw/probe", REFRESH_PATH, "/intl-app-gw/probe"]
        assert saved == ["NEW"]  # persisted once, after the refresh

    def test_the_retry_is_not_itself_retried(self):
        # The retried request is sent with allow_token_refresh=False, so a second
        # expired answer surfaces as the auth error instead of looping.
        client = make_client([EXPIRED, REFRESH_OK, EXPIRED])
        with pytest.raises(DeepalAuthError, match="APP_1_1_02_004"):
            asyncio.run(client._post("/intl-app-gw/probe"))
        assert paths(client) == ["/intl-app-gw/probe", REFRESH_PATH, "/intl-app-gw/probe"]

    def test_a_failed_refresh_raises_the_original_auth_error(self):
        # The refresh-token call itself answers expired; it does not try to
        # refresh again (allow_token_refresh=False), so _post raises.
        client = make_client([EXPIRED, EXPIRED])
        with pytest.raises(DeepalAuthError):
            asyncio.run(client._post("/intl-app-gw/probe"))
        assert paths(client) == ["/intl-app-gw/probe", REFRESH_PATH]

    def test_no_refresh_token_means_no_refresh_attempt(self):
        client = make_client([EXPIRED], refresh_token=None)
        with pytest.raises(DeepalAuthError):
            asyncio.run(client._post("/intl-app-gw/probe"))
        assert paths(client) == ["/intl-app-gw/probe"]

    def test_refresh_is_not_attempted_when_disabled(self):
        client = make_client([EXPIRED])
        with pytest.raises(DeepalAuthError):
            asyncio.run(client._post("/intl-app-gw/probe", allow_token_refresh=False))
        assert paths(client) == ["/intl-app-gw/probe"]

    def test_other_auth_codes_are_not_refreshed(self):
        client = make_client([{"success": False, "code": "AUTH_FAIL", "msg": "no"}])
        with pytest.raises(DeepalAuthError, match="AUTH_FAIL"):
            asyncio.run(client._post("/intl-app-gw/probe"))
        assert paths(client) == ["/intl-app-gw/probe"]

    def test_app_005_is_also_refreshed(self):
        client = make_client(
            [{"success": False, "code": "APP_1_1_02_005", "msg": "x"}, REFRESH_OK, {"success": True, "data": 7}]
        )
        assert asyncio.run(client._post("/intl-app-gw/probe")) == 7
        assert client.tokens.access_token == "NEW"

    def test_a_concurrent_refresh_is_coalesced(self):
        # If another task refreshed while this one waited on the lock, the stored
        # token no longer matches the one the failed request used, so the helper
        # skips the refresh and lets the caller retry with the fresh token.
        client = make_client([])
        client.tokens = DeepalTokens("ALREADY-NEW", "REFRESH")
        made_no_request = asyncio.run(client._refresh_bearer_token("STALE"))
        assert made_no_request is True
        assert client._session.requests == []
