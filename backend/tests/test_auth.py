from __future__ import annotations

import pytest
from fastapi import HTTPException

import app.services.auth as auth


def test_auth_disabled_is_open(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "API_AUTH_MODE", "disabled")
    auth.require_api_key(None, None, None)


def test_auth_required_rejects_missing_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "API_AUTH_MODE", "required")
    monkeypatch.setattr(auth, "API_KEY", "long-test-secret")
    with pytest.raises(HTTPException) as caught:
        auth.require_api_key(None, None, None)
    assert caught.value.status_code == 401


def test_auth_required_accepts_only_matching_bearer(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(auth, "API_AUTH_MODE", "required")
    monkeypatch.setattr(auth, "API_KEY", "long-test-secret")
    auth.require_api_key(None, "Bearer long-test-secret", None)
    with pytest.raises(HTTPException) as wrong:
        auth.require_api_key(None, "Bearer wrong-secret", None)
    assert wrong.value.status_code == 401
