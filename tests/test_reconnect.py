"""Reconnect behaviour of DeviceConnection against a scripted MQTT client."""
import asyncio
import threading
from unittest.mock import MagicMock, patch

import pytest

from custom_components.philips_airplus import device_connection as dc

INFO = {"endpoint": "broker", "path": "/mqtt", "client_id": "client"}


class FakeClient:
    """Plays one step per instance: "ok", "refuse", "rejected" or "silent"."""

    script: list[str] = []
    made: list["FakeClient"] = []

    def __init__(self, **kwargs):
        self.step = self.script.pop(0) if self.script else "ok"
        self.closed = False
        self.made.append(self)

    def __getattr__(self, name):
        return lambda *args, **kwargs: None

    def connect(self, *args, **kwargs):
        if self.step == "refuse":
            raise OSError("refused")

    def loop_start(self):
        if self.step in ("ok", "rejected"):
            rc = 0 if self.step == "ok" else 5
            threading.Thread(target=self.on_connect, args=(self, None, None, rc)).start()

    def disconnect(self):
        self.closed = True

    def drop(self):
        thread = threading.Thread(target=self.on_disconnect, args=(self, None, None, 128))
        thread.start()
        thread.join()


@pytest.fixture
async def make(hass):
    connections = []

    def _make(*script, fetch=None):
        FakeClient.script, FakeClient.made = list(script), []
        connection = dc.DeviceConnection(hass, "dev1", MagicMock(), None)
        connection._fetch_mqtt_info = fetch or (lambda: INFO)
        connections.append(connection)
        return connection

    with (
        patch.object(dc.mqtt, "Client", FakeClient),
        patch.object(dc, "RECONNECT_MIN", 0.01),
        patch.object(dc, "RECONNECT_MAX", 0.04),
        patch.object(dc, "CONNACK_TIMEOUT", 0.05),
    ):
        yield _make
        for connection in connections:
            await connection.async_shutdown()
        await asyncio.sleep(0.1)


async def until(condition):
    async with asyncio.timeout(3):
        while not condition():
            await asyncio.sleep(0.005)


async def test_disconnect_log_shows_the_reason(make, caplog):
    caplog.set_level("INFO", logger=dc.__name__)
    connection = make("ok")
    assert await connection.async_connect()
    FakeClient.made[0].drop()
    assert "disconnected rc=128" in caplog.text


async def test_retries_until_connected(make):
    connection = make("refuse", "rejected", "silent", "refuse", "refuse", "ok")
    assert not await connection.async_connect()
    await until(lambda: connection._connected and not connection._reconnecting)
    assert len(FakeClient.made) == 6
    assert connection._reconnect_delay == dc.RECONNECT_MIN  # backoff reset
    assert all(client.closed for client in FakeClient.made[:-1])


async def test_retries_when_the_cloud_api_fails(make):
    calls = []

    def fetch():
        calls.append(1)
        if len(calls) < 5:
            raise RuntimeError("503")
        return INFO

    connection = make(fetch=fetch)
    await connection.async_connect()
    await until(lambda: connection._connected)
    assert len(calls) == 5


async def test_reconnects_after_every_drop(make):
    connection = make("ok", "refuse", "refuse", "ok", "ok")
    assert await connection.async_connect()
    FakeClient.made[0].drop()
    await until(lambda: len(FakeClient.made) == 4 and connection._connected)
    FakeClient.made[3].drop()
    await until(lambda: len(FakeClient.made) == 5 and connection._connected)


async def test_late_drop_of_a_replaced_client_is_ignored(make):
    connection = make("refuse", "ok")
    await connection.async_connect()
    await until(lambda: connection._connected)
    FakeClient.made[0].drop()
    assert connection._connected


async def test_parallel_connects_share_one_client(make):
    connection = make()
    assert all(await asyncio.gather(*(connection.async_connect() for _ in range(3))))
    assert len(FakeClient.made) == 1


async def test_shutdown_stops_retrying(make):
    connection = make(*["refuse"] * 100)
    await connection.async_connect()
    await until(lambda: len(FakeClient.made) >= 3)
    await connection.async_shutdown()
    await until(lambda: not connection._reconnecting)
    made = len(FakeClient.made)
    await asyncio.sleep(0.15)
    assert len(FakeClient.made) == made


async def test_shutdown_releases_a_pending_connack_wait(make):
    with patch.object(dc, "CONNACK_TIMEOUT", 30):
        connection = make("silent")
        task = asyncio.create_task(connection.async_connect())
        await until(lambda: FakeClient.made)
        await asyncio.sleep(0.02)
        await connection.async_shutdown()
        assert await asyncio.wait_for(task, 1) is False


async def test_rejected_sign_in_asks_the_user_and_keeps_retrying(make):
    connection = make(fetch=MagicMock(side_effect=[dc.auth.AuthRejectedError("no"), INFO]))
    connection.auth_data = MagicMock()
    await connection.async_connect()
    connection.auth_data.start_reauth.assert_called_once()
    await until(lambda: connection._connected)


def test_rejected_token_is_replaced():
    connection = dc.DeviceConnection(MagicMock(), "dev1", MagicMock(), MagicMock())
    reply = (401, '{"meta": {"code": 10002}}')
    with (
        patch.object(dc.auth, "_request", return_value=reply),
        pytest.raises(dc.auth.TokenRejectedError),
    ):
        connection._fetch_mqtt_info()
    connection.auth_data.forget_jwt.assert_called_once()


@pytest.mark.parametrize(
    "payload", [b"[]", b"null", b'{"state": null}', b'{"state": {"reported": []}}']
)
def test_unexpected_replies_are_ignored(payload):
    connection = dc.DeviceConnection(MagicMock(), "dev1", MagicMock(), None)
    connection._on_message(None, None, MagicMock(topic="x/get/accepted", payload=payload))
    connection.hass.loop.call_soon_threadsafe.assert_not_called()


async def test_unsent_command_raises(make):
    connection = make("ok")
    assert await connection.async_connect()
    connection._client.publish = lambda *args, **kwargs: MagicMock(rc=4)
    with pytest.raises(dc.HomeAssistantError, match="not sent"):
        await connection.async_set_desired({"D03102": 1})
