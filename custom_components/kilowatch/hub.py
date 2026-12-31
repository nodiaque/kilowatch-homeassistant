"""What the three connection modes have in common."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_send


class Hub:
    commands = False      # can stop and resume

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.data: dict = {}
        self.available = True
        self.signal = f"kilowatch_{entry.entry_id}"

    @callback
    def notify(self) -> None:
        async_dispatcher_send(self.hass, self.signal)

    async def async_start(self) -> None:
        raise NotImplementedError

    async def async_command(self, kind: str) -> None:
        raise NotImplementedError
