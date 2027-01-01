"""Per-device MQTT-over-WSS connection to the Philips Air+ AWS IoT device shadow.

Each device gets its own paho websocket client. The WSS URL from ``mqttInfo``
works for one connection only and the ``client_id`` changes with every call, so
each (re)connect fetches ``mqttInfo`` again and builds a new client. paho's own
reconnect would reuse the old URL. It is turned off, and this module reconnects
with a growing delay instead.

paho runs its network loop and the ``on_*`` callbacks in its own thread. They hand
over to the HA loop with ``call_soon_threadsafe``. Commands run on the HA loop and
call ``client.publish``, which is thread-safe and does not wait for the network.
"""
from __future__ import annotations

import asyncio
import json
import logging
from threading import Event
from urllib.parse import urlparse

import paho.mqtt.client as mqtt
from homeassistant.exceptions import HomeAssistantError
from homeassistant.util.ssl import client_context

from . import airmatters_auth as auth
from .const import (
    CONNACK_TIMEOUT,
    RECONNECT_MAX,
    RECONNECT_MIN,
    TOPIC_GET,
    TOPIC_GET_ACCEPTED,
    TOPIC_GET_REJECTED,
    TOPIC_UPDATE,
    TOPIC_UPDATE_ACCEPTED,
    TOPIC_UPDATE_DOCUMENTS,
    TOPIC_UPDATE_REJECTED,
)

_LOGGER = logging.getLogger(__name__)


class DeviceConnection:
    """One persistent MQTT-over-WSS connection to one device's shadow."""

    def __init__(self, hass, device_id, coordinator, auth_data):
        self.hass = hass
        self.device_id = device_id
        self.coordinator = coordinator
        self.auth_data = auth_data

        self._client: mqtt.Client | None = None
        self._info: dict | None = None          # latest mqttInfo entry for this device
        self._connected = False
        self._connect_event = Event()            # set on CONNACK
        self._stopping = False
        self._reconnect_delay = RECONNECT_MIN
        self._reconnecting = False               # only touched on the HA loop
        self._connect_lock = asyncio.Lock()      # one connect attempt at a time
        self._stop_event = asyncio.Event()       # wakes the reconnect loop on shutdown

        # topics (filled on connect, thing == device_id)
        self._topic_get = TOPIC_GET.format(thing=device_id)
        self._topic_get_accepted = TOPIC_GET_ACCEPTED.format(thing=device_id)
        self._topic_get_rejected = TOPIC_GET_REJECTED.format(thing=device_id)
        self._topic_update = TOPIC_UPDATE.format(thing=device_id)
        self._topic_update_accepted = TOPIC_UPDATE_ACCEPTED.format(thing=device_id)
        self._topic_update_rejected = TOPIC_UPDATE_REJECTED.format(thing=device_id)
        self._topic_update_documents = TOPIC_UPDATE_DOCUMENTS.format(thing=device_id)

    # ------------------------------------------------------------------ connect
    async def async_connect(self) -> bool:
        """Connect unless already connected. On failure, keep retrying in the background."""
        async with self._connect_lock:
            if self._stopping:
                return False
            if self._connected:
                return True
            if await self._async_connect_once():
                return True
        self._schedule_reconnect()
        return False

    async def _async_connect_once(self) -> bool:
        """Fetch fresh mqttInfo, build a client, connect, wait for CONNACK."""
        # Tear down any previous client/socket before creating a new one.
        await self.hass.async_add_executor_job(self._teardown_client)
        try:
            info = await self.hass.async_add_executor_job(self._fetch_mqtt_info)
        except auth.AuthRejectedError as err:
            _LOGGER.warning("Philips Air+ %s: sign-in rejected: %s", self.device_id, err)
            self.coordinator.set_connection_state(connected=False, error=str(err))
            self.auth_data.start_reauth()
            return False
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Philips Air+ %s: mqttInfo fetch failed: %s", self.device_id, err)
            self.coordinator.set_connection_state(connected=False, error=str(err))
            return False
        if self._stopping:
            return False
        self._info = info
        host = info["endpoint"]
        path = info["path"]
        client_id = info["client_id"]

        client = mqtt.Client(
            callback_api_version=mqtt.CallbackAPIVersion.VERSION2,
            client_id=client_id,
            transport="websockets",
            clean_session=True,
            reconnect_on_failure=False,   # we manage reconnect (URL is single-use)
        )
        # HA's shared SSL context, which verifies certificates. paho's tls_set()
        # would load the CA files here and block the event loop.
        client.tls_set_context(client_context())

        # paho adds an Origin header, which AWS IoT rejects.
        def _strip_origin(headers):
            headers.pop("Origin", None)
            return headers

        client.ws_set_options(path=path, headers=_strip_origin)
        client.on_connect = self._on_connect
        client.on_disconnect = self._on_disconnect
        client.on_message = self._on_message
        client.on_connect_fail = self._on_connect_fail
        self._client = client
        self._connect_event.clear()

        try:
            await self.hass.async_add_executor_job(
                lambda: client.connect(host, 443, keepalive=30))
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Philips Air+ %s: MQTT connect failed: %s", self.device_id, err)
            self.coordinator.set_connection_state(connected=False, error=str(err))
            return False

        if self._stopping:
            client.disconnect()
            return False
        client.loop_start()

        # Wait for CONNACK off the loop (the event is set from the paho thread).
        await self.hass.async_add_executor_job(self._connect_event.wait, CONNACK_TIMEOUT)
        if self._stopping:
            return False
        if not self._connected:
            _LOGGER.warning("Philips Air+ %s: no CONNACK within timeout", self.device_id)
            self.coordinator.set_connection_state(connected=False, error="no CONNACK")
            return False

        self._reconnect_delay = RECONNECT_MIN
        return True

    def _fetch_mqtt_info(self) -> dict:
        jwt = self.auth_data.get_jwt()
        try:
            info = auth.get_mqtt_info(jwt, [self.device_id])
        except auth.TokenRejectedError:
            # The token may have become invalid early. The next attempt gets a new one.
            self.auth_data.forget_jwt()
            raise
        if self.device_id not in info:
            raise RuntimeError(f"mqttInfo returned no entry for {self.device_id}")
        mi = info[self.device_id]
        # ``endpoint`` is the broker's host name, ``path`` the signed part of the URL.
        return {
            "endpoint": mi.get("endpoint") or mi["host"],
            "path": mi["path"],
            "client_id": mi["client_id"],
        }

    # ----------------------------------------------------------- paho callbacks (network thread)
    def _on_connect(self, client, userdata, flags, rc, properties=None):
        if client is not self._client:  # late callback of a replaced client
            return
        if rc != 0:
            _LOGGER.warning("Philips Air+ %s: CONNACK rejected rc=%s", self.device_id, rc)
            self._connected = False
            self._connect_event.set()   # unblock the waiter (it will see _connected False)
            return
        _LOGGER.info("Philips Air+ %s: connected (client_id=%s)", self.device_id, self._info["client_id"][:12] if self._info else "?")
        self._connected = True
        for tp in (
            self._topic_get_accepted,
            self._topic_get_rejected,
            self._topic_update_accepted,
            self._topic_update_rejected,
            self._topic_update_documents,
        ):
            client.subscribe(tp, qos=1)
        # Pull the current state immediately.
        self.request_shadow_get()
        self._connect_event.set()
        self.coordinator.set_connection_state(connected=True)

    def request_shadow_get(self) -> None:
        """Request the current state. Can be called from the HA loop and the paho thread."""
        if self._client is None or not self._connected:
            return
        self._client.publish(self._topic_get, "{}", qos=1)

    def _on_connect_fail(self, client, userdata):
        if client is not self._client:  # late callback of a replaced client
            return
        _LOGGER.warning("Philips Air+ %s: paho connect_fail", self.device_id)
        self._connected = False
        self._connect_event.set()
        self.coordinator.set_connection_state(connected=False, error="connect_fail")

    def _on_disconnect(self, client, userdata, *args, **kwargs):
        if client is not self._client:  # late callback of a replaced client
            return
        was = self._connected
        self._connected = False
        # Callback API v2 passes (disconnect_flags, reason_code, properties).
        rc = args[1] if len(args) > 1 else kwargs.get("reason_code", "?")
        _LOGGER.info("Philips Air+ %s: disconnected rc=%s", self.device_id, rc)
        self.coordinator.set_connection_state(connected=False)
        # The reason does not tell why the broker closed the connection: paho reports
        # every lost connection as 128 "Unspecified error". The URL is used up, so
        # reconnecting needs a new one.
        if was and not self._stopping:
            self._schedule_reconnect()

    def _on_message(self, client, userdata, msg):
        topic = msg.topic
        try:
            pl = json.loads(msg.payload.decode("utf-8", "replace"))
        except Exception:  # noqa: BLE001
            return
        if not isinstance(pl, dict):
            return
        reported = None
        if topic.endswith("/get/accepted"):
            reported = (pl.get("state") or {}).get("reported")
        elif topic.endswith("/get/rejected"):
            _LOGGER.warning("Philips Air+ %s: shadow/get rejected: %s", self.device_id, pl)
            return
        elif topic.endswith("/update/accepted"):
            # Only contains the changed values. The full state follows on
            # /update/documents.
            return
        elif topic.endswith("/update/rejected"):
            _LOGGER.warning("Philips Air+ %s: shadow/update rejected: %s", self.device_id, pl)
            return
        elif topic.endswith("/update/documents"):
            # documents = {"previous":{...},"current":{"state":{"reported":{...}}}}
            cur = pl.get("current")
            if isinstance(cur, dict):
                reported = (cur.get("state") or {}).get("reported")
        if isinstance(reported, dict):
            self._push_reported(reported)

    # -------------------------------------------------------------- loop bridge
    def _push_reported(self, reported: dict):
        """Called from the paho network thread: hand over to the HA loop."""
        loop = self.hass.loop
        loop.call_soon_threadsafe(self._dispatch_reported, reported)

    def _dispatch_reported(self, reported: dict):
        """Runs on the HA loop: update the coordinator and its entities."""
        self.coordinator.threadsafe_set_data(reported)

    # -------------------------------------------------------------- commands (HA loop)
    async def async_set_desired(self, desired: dict) -> None:
        """Send a command: write ``desired`` values to the shadow."""
        if not self._connected:
            await self.async_connect()
        if not self._connected or self._client is None:
            raise HomeAssistantError(f"Philips Air+ {self.device_id} not connected")
        payload = json.dumps({"state": {"desired": desired}})
        _LOGGER.debug("Philips Air+ %s: publish desired %s", self.device_id, payload)
        info = self._client.publish(self._topic_update, payload, qos=1)
        if info.rc != mqtt.MQTT_ERR_SUCCESS:
            raise HomeAssistantError(
                f"Philips Air+ {self.device_id}: command not sent ({mqtt.error_string(info.rc)})"
            )
        # No need to wait: the entity state changes once the device reports the new
        # values on /update/documents.

    # -------------------------------------------------------------- reconnect / shutdown
    def _schedule_reconnect(self):
        """Thread-safe: start the reconnect loop unless it is already running."""
        self.hass.loop.call_soon_threadsafe(self._start_reconnect)

    def _start_reconnect(self):
        if self._stopping or self._reconnecting or self._connected:
            return
        self._reconnecting = True
        self.hass.async_create_background_task(
            self._reconnect(), f"philips_airplus reconnect {self.device_id}"
        )

    async def _reconnect(self):
        """Retry with exponential backoff until connected or shut down."""
        try:
            while not self._stopping and not self._connected:
                delay = self._reconnect_delay
                self._reconnect_delay = min(delay * 2, RECONNECT_MAX)
                _LOGGER.info("Philips Air+ %s: reconnecting in %ss", self.device_id, delay)
                try:
                    await asyncio.wait_for(self._stop_event.wait(), delay)
                except TimeoutError:
                    pass
                try:
                    await self.async_connect()
                except Exception as err:  # noqa: BLE001
                    _LOGGER.warning("Philips Air+ %s: reconnect error: %s", self.device_id, err)
        finally:
            self._reconnecting = False

    def _teardown_client(self):
        # Detach first, so late callbacks of the old client are ignored.
        client, self._client = self._client, None
        self._connected = False
        if client is None:
            return
        try:
            client.loop_stop()
        except Exception:  # noqa: BLE001
            pass
        try:
            client.disconnect()
        except Exception:  # noqa: BLE001
            pass

    async def async_shutdown(self):
        self._stopping = True
        self._stop_event.set()
        self._connect_event.set()  # release a pending CONNACK wait
        await self.hass.async_add_executor_job(self._teardown_client)
