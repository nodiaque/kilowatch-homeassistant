"""Talk to a Kilowatch server (server/kilowatch_cloud.py) as a signed-in browser would."""
from __future__ import annotations

import asyncio
import hashlib
import hmac
from datetime import timedelta

import aiohttp

from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, CONF_URL
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_create_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .const import CONF_CAR
from .hub import Hub


class AuthError(Exception):
    pass


class ServerError(Exception):
    pass


class Client:
    def __init__(self, hass, url: str, email: str, password: str) -> None:
        self.url = url.rstrip("/")
        self.email = email
        self.password = password
        self.token: str | None = None
        # the cookie is sent by hand: the shared jar ignores cookies from IP addresses
        self.session = async_create_clientsession(hass, cookie_jar=aiohttp.DummyCookieJar())

    async def _request(self, method: str, path: str, **kw):
        headers = {"Cookie": f"kwc={self.token}"} if self.token else {}
        try:
            async with asyncio.timeout(15):
                async with self.session.request(
                    method, self.url + path, headers=headers, allow_redirects=False, **kw
                ) as r:
                    body = await r.json() if r.content_type == "application/json" else None
                    return r.status, r.headers.get("Location", ""), r.cookies, body
        except (aiohttp.ClientError, TimeoutError, ValueError) as err:
            raise ServerError(str(err)) from err

    async def login(self) -> None:
        self.token = None
        status, _, cookies, _ = await self._request(
            "POST", "/login",   # servers before 0.2.3 read "email", newer ones "username"
            data={"username": self.email, "email": self.email, "password": self.password}
        )
        if status == 303 and "kwc" in cookies:
            self.token = cookies["kwc"].value
        elif status == 200:
            raise AuthError
        else:
            raise ServerError(f"HTTP {status}")

    async def cars(self) -> list[dict]:
        if not self.token:
            await self.login()
        status, _, _, body = await self._request("GET", "/api/cars")
        if status == 401:
            await self.login()
            status, _, _, body = await self._request("GET", "/api/cars")
        if status != 200 or not isinstance(body, list):
            raise ServerError(f"HTTP {status}")
        return body

    async def command(self, car: int, kind: str) -> None:
        await self.cars()          # makes sure the sign-in is still good
        csrf = hmac.new(self.token.encode(), b"csrf", hashlib.sha256).hexdigest()[:32]
        status, location, _, _ = await self._request("POST", f"/car/{car}/{kind}", data={"csrf": csrf})
        if status != 303 or location != "/":
            raise ServerError(f"The server refused the request (HTTP {status})")


class ClientHub(Hub):
    commands = True

    async def async_start(self) -> None:
        d = self.entry.data
        self.client = Client(self.hass, d[CONF_URL], d[CONF_EMAIL], d[CONF_PASSWORD])
        try:
            await self._fetch()
        except AuthError as err:
            raise ConfigEntryAuthFailed from err
        except ServerError as err:
            raise ConfigEntryNotReady(str(err)) from err
        self._stop_poll = async_track_time_interval(self.hass, self._poll, timedelta(seconds=30))
        self.entry.async_on_unload(self._stop_poll)

    async def _fetch(self) -> None:
        for car in await self.client.cars():
            if car["id"] == self.entry.data[CONF_CAR]:
                self.data = car["status"] if "time" in car["status"] else {}
                self.available = True
                return
        raise ServerError("The car is no longer on the server")

    async def _poll(self, _now) -> None:
        try:
            await self._fetch()
        except AuthError:
            self.available = False
            self._stop_poll()      # the reload after signing in again restarts it
            self.entry.async_start_reauth(self.hass)
        except ServerError:
            self.available = False
        self.notify()

    async def async_command(self, kind: str) -> None:
        try:
            await self.client.command(self.entry.data[CONF_CAR], kind)
        except (AuthError, ServerError) as err:
            raise HomeAssistantError(f"Kilowatch server: {err or 'sign-in failed'}") from err
