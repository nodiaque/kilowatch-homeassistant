from __future__ import annotations

import json
import logging

from homeassistant.components import mqtt
from homeassistant.core import callback
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_TOPIC
from .hub import Hub

_LOGGER = logging.getLogger(__name__)


class MqttHub(Hub):
    async def async_start(self) -> None:
        if not await mqtt.async_wait_for_mqtt_client(self.hass):
            raise ConfigEntryNotReady("MQTT is not available")
        self.entry.async_on_unload(await mqtt.async_subscribe(
            self.hass, f"{self.entry.data[CONF_TOPIC]}/status", self._received
        ))

    @callback
    def _received(self, msg) -> None:
        try:
            data = json.loads(msg.payload)
        except ValueError:
            _LOGGER.warning("Ignoring invalid JSON on %s", msg.topic)
            return
        # "unknown" means the car has no reading yet: keep the last values
        if isinstance(data, dict) and "time" in data:
            self.data = data
            self.notify()
