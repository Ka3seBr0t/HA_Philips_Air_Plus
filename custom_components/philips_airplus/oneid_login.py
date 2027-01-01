"""Email + OTP login for the Philips HomeID / Gigya backend.

Two calls are enough, no OAuth/PKCE (verified with a real account, 2026-07-02):

    POST accounts.auth.otp.email.sendCode  {email}        -> vToken
    POST accounts.auth.otp.email.login     {email, code, vToken}  -> UID

The ``UID`` in the second response is the gaoda/air-matters ``user_id`` that
``airmatters_auth.get_jwt`` needs. Other integrations use an OIDC/PKCE exchange
(``/authorize`` -> ``/token`` -> ``/user/self/get-id``). That returns a different
id, with which gaoda's deviceList is empty, so it is not used here.

The ``vToken`` is all that links the two calls. No cookies are needed.
"""
from __future__ import annotations

import requests

GIGYA_API_URL = "https://cdc.accounts.home.id"
GIGYA_API_KEY = "4_JGZWlP8eQHpEqkvQElolbA"  # identifies the app, not a secret

_TIMEOUT = 30


class OneIdError(Exception):
    """Raised on any Gigya OTP error response."""


def _post(method: str, fields: dict) -> dict:
    """Call Gigya. A network problem or a reply that is not JSON raises OneIdError."""
    try:
        r = requests.post(
            f"{GIGYA_API_URL}/{method}",
            data={**fields, "apiKey": GIGYA_API_KEY, "format": "json"},
            timeout=_TIMEOUT,
        )
        return r.json()
    except (requests.RequestException, ValueError) as err:
        raise OneIdError(f"No usable answer from Philips: {type(err).__name__}") from err


def request_otp(email: str) -> str:
    """Trigger the emailed code. Returns the vToken needed to verify it."""
    data = _post("accounts.auth.otp.email.sendCode", {"email": email})
    if data.get("errorCode", -1) != 0:
        raise OneIdError(data.get("errorMessage", str(data)))
    vtoken = data.get("vToken")
    if not vtoken:
        raise OneIdError("No vToken in OTP response")
    return vtoken


def verify_otp(email: str, code: str, vtoken: str) -> str:
    """Verify the emailed code. Returns the gaoda ``user_id`` (Gigya ``UID``)."""
    data = _post(
        "accounts.auth.otp.email.login", {"email": email, "code": code, "vToken": vtoken}
    )
    error_code = data.get("errorCode", -1)
    if error_code == 206001:
        raise OneIdError(
            "Account pending registration: sign in once in the official "
            "Philips app first, then retry."
        )
    if error_code != 0:
        raise OneIdError(data.get("errorMessage", str(data)))
    user_id = data.get("UID")
    if not user_id:
        raise OneIdError("No UID in OTP verify response")
    return user_id


if __name__ == "__main__":
    # Offline self-check of the error handling with made-up responses.
    from unittest.mock import patch

    class _FakeResponse:
        def __init__(self, payload: dict) -> None:
            self._payload = payload

        def json(self) -> dict:
            return self._payload

    def _fake_post(_url, **_kw):
        return _FakeResponse(_fake_post.next_payload)

    with patch("requests.post", _fake_post):
        _fake_post.next_payload = {"errorCode": 0, "vToken": "vtok123"}
        assert request_otp("a@b.com") == "vtok123"

        _fake_post.next_payload = {"errorCode": 0, "UID": "deadbeef"}
        assert verify_otp("a@b.com", "123456", "vtok123") == "deadbeef"

        _fake_post.next_payload = {"errorCode": 206001}
        try:
            verify_otp("a@b.com", "123456", "vtok123")
            raise AssertionError("expected OneIdError for pending registration")
        except OneIdError as err:
            assert "official Philips app" in str(err)

        _fake_post.next_payload = {"errorCode": 400006, "errorMessage": "bad"}
        try:
            verify_otp("a@b.com", "000000", "vtok123")
            raise AssertionError("expected OneIdError for generic failure")
        except OneIdError:
            pass

        _fake_post.next_payload = {"errorCode": 0}  # missing UID
        try:
            verify_otp("a@b.com", "123456", "vtok123")
            raise AssertionError("expected OneIdError for missing UID")
        except OneIdError:
            pass

    print("oneid_login: self-check OK")
