"""Sign-in problems at startup: ask for a new sign-in only if Philips rejects the account."""
import json
import urllib.error
from unittest.mock import patch

import pytest
from homeassistant.config_entries import SOURCE_REAUTH, ConfigEntryState
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.philips_airplus import airmatters_auth as auth
from custom_components.philips_airplus.const import DOMAIN

REJECTED = (401, json.dumps({"meta": {"code": 10001, "message": "Lack of Signature"}}))
OK = (200, json.dumps({"meta": {"code": 0}, "data": {"token": "jwt"}}))


async def start(hass, request):
    entry = MockConfigEntry(
        domain=DOMAIN, version=2, data={"user_id": "uid", "msecret": "s"}
    )
    entry.add_to_hass(hass)
    with patch.object(auth, "_request", side_effect=request), patch.object(auth.time, "sleep"):
        await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()
    reauth = [
        flow
        for flow in hass.config_entries.flow.async_progress()
        if flow["context"]["source"] == SOURCE_REAUTH
    ]
    return entry, reauth


@pytest.mark.parametrize(
    "reply",
    [
        (None, "URLError: no internet"),
        (503, "<html>unavailable</html>"),
        (503, json.dumps({"meta": {"code": 503}})),
        (429, json.dumps({"meta": {"code": 429}})),
    ],
)
async def test_unreachable_cloud_is_retried_without_reauth(hass, reply):
    entry, reauth = await start(hass, lambda *args, **kwargs: reply)
    assert entry.state is ConfigEntryState.SETUP_RETRY
    assert reauth == []
    await hass.config_entries.async_unload(entry.entry_id)  # cancel the retry timer


async def test_rejected_sign_in_starts_reauth(hass):
    entry, reauth = await start(hass, lambda *args, **kwargs: REJECTED)
    assert entry.state is ConfigEntryState.SETUP_ERROR
    assert len(reauth) == 1


def test_get_jwt_retries_a_temporary_503():
    with (
        patch.object(auth, "_request", side_effect=[(503, "<html>"), OK]),
        patch.object(auth.time, "sleep"),
    ):
        assert auth.get_jwt("PHILIPS:uid", "s") == "jwt"


def test_get_jwt_gives_up_quickly_without_network():
    with (
        patch("urllib.request.urlopen", side_effect=urllib.error.URLError("offline")) as urlopen,
        patch.object(auth.time, "sleep"),
        pytest.raises(RuntimeError, match="offline"),
    ):
        auth.get_jwt("PHILIPS:uid", "s")
    assert urlopen.call_count == 5
