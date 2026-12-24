"""Errors raised by the Deepal cloud client."""

from __future__ import annotations


class DeepalApiError(Exception):
    """Base API error."""


class DeepalAuthError(DeepalApiError):
    """Authentication failed or token expired."""


class DeepalCommandAuthError(DeepalAuthError):
    """Remote command key/session authentication failed."""


class DeepalCommandNotReady(DeepalApiError):
    """Remote command prerequisites are missing."""


class DeepalRateLimitError(DeepalApiError):
    """The API rate-limited the request."""

    def __init__(self, message: str = "", *, retry_after: float | None = None) -> None:
        super().__init__(message)
        self.retry_after = retry_after  # seconds the gateway asked us to wait, if it said


class DeepalSessionInvalidated(DeepalApiError):
    """The gateway says the session token is invalid or expired (recognised by its message).

    Deliberately not a DeepalAuthError: raised from the CA bootstrap, where an
    account the gateway always rejects would otherwise be pushed into a re-login
    loop (and the rate limits that come with repeated logins). The coordinator
    refreshes the session once and otherwise falls back.
    """
