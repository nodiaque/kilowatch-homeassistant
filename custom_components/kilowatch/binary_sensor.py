from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass as DC,
    BinarySensorEntity,
    BinarySensorEntityDescription as Desc,
)

from .entity import KilowatchEntity

SENSORS = (
    Desc(key="plugged", name="Plugged in", device_class=DC.PLUG),
    Desc(key="charging", name="Charging", device_class=DC.BATTERY_CHARGING),
    Desc(key="conditioning", name="Battery conditioning", device_class=DC.RUNNING),
    Desc(key="charge_port", name="Charge port door", device_class=DC.DOOR),
)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(KilowatchBinarySensor(entry, d) for d in SENSORS)


class KilowatchBinarySensor(KilowatchEntity, BinarySensorEntity):
    @property
    def is_on(self) -> bool | None:
        value = self.data.get(self.entity_description.key)
        if value in ("open", "closed"):
            return value == "open"
        return value if isinstance(value, bool) else None
