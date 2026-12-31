from __future__ import annotations

from homeassistant.components.button import ButtonEntity, ButtonEntityDescription as Desc
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import entity_registry as er
from homeassistant.util import slugify

from .const import DOMAIN
from .entity import KilowatchEntity

CHARGE = Desc(key="charge_control")


async def async_setup_entry(hass, entry, async_add_entities):
    # drop the two buttons of 0.2.0
    registry = er.async_get(hass)
    uid = entry.unique_id or entry.entry_id
    for old in ("stop", "resume"):
        if entity_id := registry.async_get_entity_id("button", DOMAIN, f"{uid}_{old}"):
            registry.async_remove(entity_id)
    async_add_entities([ChargeButton(entry, CHARGE)])


class ChargeButton(KilowatchEntity, ButtonEntity):
    """Stop or Resume, whichever applies to the car's last status."""

    def __init__(self, entry, description) -> None:
        super().__init__(entry, description)
        # the name changes, so the entity id must not come from it
        self.entity_id = f"button.{slugify(entry.title)}_charge_control"

    @property
    def action(self) -> str | None:
        data = self.data
        if data.get("control") is not True or data.get("plugged") is not True:
            return None
        if data.get("charging") is True:
            return "stop"
        return "resume" if data.get("stopped") is True else None

    @property
    def name(self) -> str:
        return {"stop": "Stop charging", "resume": "Resume charging"}.get(self.action, "Charge control")

    @property
    def icon(self) -> str:
        return {"stop": "mdi:stop-circle-outline", "resume": "mdi:play-circle-outline"}.get(
            self.action, "mdi:ev-station")

    @property
    def available(self) -> bool:
        return super().available and self.action is not None

    async def async_press(self) -> None:
        if not self.available:
            raise HomeAssistantError("There is no charge to stop or resume")
        await self.hub.async_command(self.action)
