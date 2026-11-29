"""custom_components/deepal/__init__.py - the legacy token_invalid cleanup."""

from __future__ import annotations

import types

import custom_components.deepal as init_module


class _FakeIssueRegistry:
    def __init__(self):
        self.deleted = []

    def async_delete_issue(self, hass, domain, issue_id):
        self.deleted.append((domain, issue_id))


class TestClearLegacyTokenInvalidIssue:
    def test_deletes_the_legacy_issue(self, monkeypatch):
        fake_ir = _FakeIssueRegistry()
        monkeypatch.setattr(init_module, "ir", fake_ir)
        init_module._async_clear_legacy_token_invalid_issue(types.SimpleNamespace())
        assert fake_ir.deleted == [("deepal", "token_invalid")]
