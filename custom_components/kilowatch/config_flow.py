from __future__ import annotations

import time
from typing import Any

import voluptuous as vol

from homeassistant.components import network
from homeassistant.config_entries import SOURCE_RECONFIGURE, ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_EMAIL, CONF_NAME, CONF_PASSWORD, CONF_URL
from homeassistant.core import callback
from homeassistant.helpers.selector import TextSelector, TextSelectorConfig, TextSelectorType
from homeassistant.helpers.service_info.mqtt import MqttServiceInfo

from .client import AuthError, Client, ServerError
from .const import (BASE_PATH, CONF_CAR, CONF_MODE, CONF_TOKEN, CONF_TOPIC, DEFAULT_TOPIC,
                    DOMAIN, MODE_CLIENT, MODE_MQTT, MODE_SERVER)
from .server import start_link, state

PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))


class KilowatchConfigFlow(ConfigFlow, domain=DOMAIN):
    VERSION = 1
    _topic = DEFAULT_TOPIC
    _code: str | None = None

    async def async_step_user(self, user_input=None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="user", menu_options=["ha_server", "client", "mqtt_setup"])

    # ---- MQTT

    async def async_step_mqtt(self, discovery_info: MqttServiceInfo) -> ConfigFlowResult:
        self._topic = discovery_info.topic.removesuffix("/status")
        await self.async_set_unique_id(self._topic)
        self._abort_if_unique_id_configured()
        return await self.async_step_mqtt_setup()

    async def async_step_mqtt_setup(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            from homeassistant.components.mqtt import valid_subscribe_topic

            topic = user_input[CONF_TOPIC].strip().strip("/")
            try:
                if not topic or "+" in topic or "#" in topic:
                    raise vol.Invalid("wildcard or empty")
                valid_subscribe_topic(topic)
            except vol.Invalid:
                errors[CONF_TOPIC] = "invalid_topic"
            else:
                await self.async_set_unique_id(topic)
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=user_input[CONF_NAME], data={CONF_MODE: MODE_MQTT, CONF_TOPIC: topic})
        return self.async_show_form(step_id="mqtt_setup", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_NAME, default="Kilowatch car"): str,
            vol.Required(CONF_TOPIC, default=self._topic): str,
        }))

    # ---- connect to a Kilowatch server

    async def async_step_client(self, user_input=None) -> ConfigFlowResult:
        errors = {}
        if user_input is not None:
            url = user_input[CONF_URL].strip().rstrip("/")
            if not url.startswith(("http://", "https://")):
                url = f"http://{url}"
            self._login = {CONF_URL: url, CONF_EMAIL: user_input[CONF_EMAIL].strip(),
                           CONF_PASSWORD: user_input[CONF_PASSWORD]}
            try:
                self._cars = {str(c["id"]): c["name"] for c in await self._client().cars()}
            except AuthError:
                errors["base"] = "invalid_auth"
            except ServerError:
                errors["base"] = "cannot_connect"
            else:
                if not self._cars:
                    errors["base"] = "no_cars"
                elif len(self._cars) == 1:
                    return await self._add_car(next(iter(self._cars)))
                else:
                    return await self.async_step_car()
        return self.async_show_form(step_id="client", errors=errors, data_schema=vol.Schema({
            vol.Required(CONF_URL): str,
            vol.Required(CONF_EMAIL): str,
            vol.Required(CONF_PASSWORD): PASSWORD,
        }))

    def _client(self) -> Client:
        d = self._login
        return Client(self.hass, d[CONF_URL], d[CONF_EMAIL], d[CONF_PASSWORD])

    async def async_step_car(self, user_input=None) -> ConfigFlowResult:
        if user_input is not None:
            return await self._add_car(user_input[CONF_CAR])
        return self.async_show_form(step_id="car", data_schema=vol.Schema(
            {vol.Required(CONF_CAR): vol.In(self._cars)}))

    async def _add_car(self, car: str) -> ConfigFlowResult:
        await self.async_set_unique_id(f"{self._login[CONF_URL]}#{car}")
        self._abort_if_unique_id_configured()
        return self.async_create_entry(
            title=self._cars[car], data={CONF_MODE: MODE_CLIENT, CONF_CAR: int(car), **self._login})

    async def async_step_reauth(self, entry_data) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input=None) -> ConfigFlowResult:
        entry = self._get_reauth_entry()
        errors = {}
        if user_input is not None:
            self._login = {**entry.data, CONF_PASSWORD: user_input[CONF_PASSWORD]}
            try:
                await self._client().cars()
            except AuthError:
                errors["base"] = "invalid_auth"
            except ServerError:
                errors["base"] = "cannot_connect"
            else:
                return self.async_update_reload_and_abort(entry, data=self._login)
        return self.async_show_form(step_id="reauth_confirm", errors=errors,
                                    data_schema=vol.Schema({vol.Required(CONF_PASSWORD): PASSWORD}))

    # ---- Home Assistant as the server

    async def async_step_reconfigure(self, user_input=None) -> ConfigFlowResult:
        if self._get_reconfigure_entry().data.get(CONF_MODE) != MODE_SERVER:
            return self.async_abort(reason="nothing_to_change")
        return await self.async_step_ha_server()

    async def async_step_ha_server(self, user_input=None) -> ConfigFlowResult:
        errors = {}
        pending = state(self.hass)["pending"]
        current = pending.get(self._code)
        if user_input is not None:
            if current and current["linked"]:
                return self._linked(pending.pop(self._code)["record"])
            errors["base"] = "not_linked"
        if not current or (not current["linked"] and current["expires"] < time.time()):
            pending.pop(self._code, None)
            self._code = start_link(self.hass)
        ip = await network.async_get_source_ip(self.hass)
        address = f"{ip}:{self.hass.config.api.port}{BASE_PATH}"
        return self.async_show_form(step_id="ha_server", errors=errors, data_schema=vol.Schema({}),
                                    description_placeholders={"address": address, "code": self._code})

    def _linked(self, record: dict) -> ConfigFlowResult:
        token = record["token"]
        state(self.hass)["handoff"][token] = record
        if self.source == SOURCE_RECONFIGURE:
            return self.async_update_reload_and_abort(
                self._get_reconfigure_entry(), data_updates={CONF_TOKEN: token})
        return self.async_create_entry(title="Kilowatch car", data={CONF_MODE: MODE_SERVER, CONF_TOKEN: token})

    @callback
    def async_remove(self) -> None:
        if self._code:
            state(self.hass)["pending"].pop(self._code, None)
