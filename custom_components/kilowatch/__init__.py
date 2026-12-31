"""Kilowatch: EV charging status from a Gen5W head unit."""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import CONF_MODE, DOMAIN, MODE_CLIENT, MODE_MQTT, MODE_SERVER


def platforms(entry: ConfigEntry) -> list[Platform]:
    base = [Platform.BINARY_SENSOR, Platform.SENSOR]
    return base if entry.data.get(CONF_MODE, MODE_MQTT) == MODE_MQTT else [*base, Platform.BUTTON]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    mode = entry.data.get(CONF_MODE, MODE_MQTT)      # 0.1 entries have no mode
    if mode == MODE_CLIENT:
        from .client import ClientHub as Hub
    elif mode == MODE_SERVER:
        from .server import ServerHub as Hub
    else:
        from .mqtt_hub import MqttHub as Hub
    entry.runtime_data = hub = Hub(hass, entry)
    await hub.async_start()
    await hass.config_entries.async_forward_entry_setups(entry, platforms(entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, platforms(entry))
    if unloaded and entry.data.get(CONF_MODE) == MODE_SERVER and not any(
            other.entry_id != entry.entry_id and other.data.get(CONF_MODE) == MODE_SERVER
            for other in hass.config_entries.async_loaded_entries(DOMAIN)):
        from .panel import async_hide
        async_hide(hass)
    return unloaded


async def async_remove_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    if entry.data.get(CONF_MODE) == MODE_SERVER:
        await Store(hass, 1, f"{DOMAIN}.{entry.entry_id}").async_remove()
