from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity import Entity, EntityDescription

from .const import DOMAIN


class KilowatchEntity(Entity):
    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, entry: ConfigEntry, description: EntityDescription) -> None:
        self.hub = entry.runtime_data
        self.entity_description = description
        uid = entry.unique_id or entry.entry_id
        self._attr_unique_id = f"{uid}_{description.key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, uid)}, name=entry.title, model="Kilowatch",
            manufacturer="zpoon", configuration_url="https://github.com/zpoon/gen5w-kilowatch"
        )

    @property
    def data(self) -> dict:
        return self.hub.data

    @property
    def available(self) -> bool:
        return self.hub.available

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(async_dispatcher_connect(
            self.hass, self.hub.signal, self.async_write_ha_state
        ))
