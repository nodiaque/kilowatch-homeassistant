"""Home Assistant as the Kilowatch server.

The car API is adapted from server/kilowatch_cloud.py of gen5w-kilowatch,
Copyright (C) 2026 Nicholas Torkos (zpoon), AGPL-3.0.
https://github.com/zpoon/gen5w-kilowatch
"""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import secrets
import time
import zipfile
from ipaddress import ip_address
from pathlib import Path

from aiohttp import web

from homeassistant.components.http import HomeAssistantView
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store
from homeassistant.util.network import is_local

from . import panel
from .const import BASE_PATH, CONF_MODE, CONF_TOKEN, DOMAIN, MODE_SERVER
from .hub import Hub

COMMAND_TTL = 12 * 3600
LINK_TTL = 15 * 60
MAX_JSON = 64 * 1024
MAX_BACKUP = 8 * 1024 * 1024
KEEP_BACKUPS = 14
SESSION_KEYS = {"start", "end", "kind", "soc0", "soc1", "kwh", "cost", "peak_kw", "estimated", "place"}


def sha(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def new_record(token: str = "") -> dict:
    return {"token": token, "status": {}, "sessions": {}, "drives": {}, "command": None, "next_id": 1}


def state(hass: HomeAssistant) -> dict:
    """pending: link code -> waiting config flow. hubs: entry id -> ServerHub."""
    if DOMAIN not in hass.data:
        hass.data[DOMAIN] = {"pending": {}, "hubs": {}, "handoff": {}, "tries": []}
        for view in (LinkView, CarView, BackupView, BackupsView):
            hass.http.register_view(view())
    return hass.data[DOMAIN]


@callback
def start_link(hass: HomeAssistant) -> str:
    pending = state(hass)["pending"]
    code = f"{secrets.randbelow(1_000_000):06d}"
    pending[code] = {"expires": time.time() + LINK_TTL, "record": new_record(), "linked": False}
    return code


class ServerHub(Hub):
    commands = True

    async def async_start(self) -> None:
        self.store = Store(self.hass, 1, f"{DOMAIN}.{self.entry.entry_id}", private=True)
        self.backups: list[dict] = []
        self.record = await self.store.async_load() or new_record(self.entry.data[CONF_TOKEN])
        shared = state(self.hass)
        fresh = shared["handoff"].pop(self.entry.data[CONF_TOKEN], None)
        folder = car_dir(self.hass, self.entry.entry_id)
        if fresh:                  # just linked: keep what the car sent meanwhile
            if fresh.get("forget"):
                self.record["drives"] = {}
            self.record["token"] = fresh["token"]
            self.record["status"] = fresh["status"] or self.record["status"]
            self.record["sessions"].update(fresh["sessions"])
            self.record["drives"].update(fresh["drives"])
        self.data = self.record["status"]
        shared["hubs"][self.entry.entry_id] = self

        @callback
        def forget() -> None:
            shared["hubs"].pop(self.entry.entry_id, None)

        self.entry.async_on_unload(forget)
        if fresh:
            await self.store.async_save(self.record)
            if fresh.get("forget"):
                await self.hass.async_add_executor_job(delete_backups, folder)
            if "backup" in fresh:
                await self.hass.async_add_executor_job(save_backup, folder, fresh["backup"])
        await self.async_refresh_backups()
        await panel.async_show(self.hass)

    async def async_refresh_backups(self) -> None:
        self.backups = await self.hass.async_add_executor_job(
            panel.read_backups, list_backups, car_dir(self.hass, self.entry.entry_id))
        self.notify()

    @callback
    def changed(self) -> None:
        self.data = self.record["status"]
        self.store.async_delay_save(lambda: self.record, 10)
        self.notify()

    async def async_command(self, kind: str) -> None:
        rec = self.record
        rec["command"] = {"id": rec["next_id"], "kind": kind, "created": time.time(),
                          "state": "pending", "message": ""}
        rec["next_id"] += 1
        await self.store.async_save(rec)
        self.notify()


def error(status: int, message: str) -> web.Response:
    return web.json_response({"error": message}, status=status)


def refuse(hass: HomeAssistant) -> web.Response:
    """A 401 makes the car forget the link, so only say it when that's certain."""
    if any(e.data.get(CONF_MODE) == MODE_SERVER and e.state is not ConfigEntryState.LOADED
           for e in hass.config_entries.async_entries(DOMAIN)):
        return error(503, "starting")
    return error(401, "car not linked")


def find_car(request: web.Request):
    """(record, hub or None) for the request's bearer token."""
    auth = request.headers.get("Authorization", "")
    if not auth.startswith("Bearer "):
        return None, None
    token = sha(auth[7:].strip())
    shared = state(request.app["hass"])
    for hub in shared["hubs"].values():
        if hmac.compare_digest(hub.record["token"], token):
            return hub.record, hub
    for record in [p["record"] for p in shared["pending"].values()] + list(shared["handoff"].values()):
        if hmac.compare_digest(record["token"], token):
            return record, None
    return None, None


async def read_json(request: web.Request) -> dict | None:
    if (request.content_length or 0) > MAX_JSON:
        return None
    try:
        body = json.loads(await request.read() or b"{}")
    except ValueError:
        return None
    return body if isinstance(body, dict) else None


def newest(items: dict, keep: int) -> dict:
    return {k: items[k] for k in sorted(items, key=int)[-keep:]}


class LinkView(HomeAssistantView):
    url = f"{BASE_PATH}/api/link"
    name = "api:kilowatch:link"
    requires_auth = False      # the car has no Home Assistant login: it has the code

    async def post(self, request: web.Request) -> web.Response:
        shared = state(request.app["hass"])
        now = time.time()
        shared["tries"] = [t for t in shared["tries"] if now - t < 600]
        if len(shared["tries"]) >= 10:
            return error(429, "too many tries")
        body = await read_json(request)
        pending = shared["pending"].get(str((body or {}).get("code", "")))
        local = request.remote and is_local(ip_address(request.remote))
        if not local or not pending or pending["linked"] or pending["expires"] < now:
            shared["tries"].append(now)
            return error(403, "That code is wrong or has expired.")
        token = secrets.token_urlsafe(32)
        pending["record"]["token"] = sha(token)
        pending["linked"] = True
        return web.json_response({"token": token, "name": "Kilowatch car"})


class CarView(HomeAssistantView):
    url = f"{BASE_PATH}/api/car/{{action}}"
    name = "api:kilowatch:car"
    requires_auth = False      # checked against the car's own token

    async def post(self, request: web.Request, action: str) -> web.Response:
        record, hub = find_car(request)
        hass = request.app["hass"]
        if record is None:
            return refuse(hass)
        if action == "backup":
            return await take_backup(hass, request, record, hub)
        body = await read_json(request)
        if body is None:
            return error(400, "json")
        answer: dict = {}
        if action == "status":
            if "time" in body:
                record["status"] = body
            cmd = record["command"]
            answer = {"commands": []}
            if cmd and cmd["state"] == "pending":
                if time.time() - cmd["created"] > COMMAND_TTL:
                    cmd["state"] = "expired"
                else:
                    cmd["state"] = "sent"
                    answer["commands"].append({"id": cmd["id"], "kind": cmd["kind"]})
        elif action == "ack":
            cmd = record["command"]
            if cmd and cmd["id"] == body.get("id"):
                cmd["state"] = "done" if body.get("ok") else "failed"
                cmd["message"] = str(body.get("message", ""))[:300]
        elif action == "session":
            if not isinstance(body.get("start"), int):
                return error(400, "start")
            record["sessions"][str(body["start"])] = {k: v for k, v in body.items() if k in SESSION_KEYS}
            record["sessions"] = newest(record["sessions"], 500)
        elif action == "drives":
            drives = body.get("drives")
            if not isinstance(drives, list) or len(drives) > 200:
                return error(400, "drives")
            for d in drives:
                if isinstance(d, dict) and isinstance(d.get("start"), int):
                    record["drives"][str(d["start"])] = d
            record["drives"] = newest(record["drives"], 3000)
        elif action == "forget-drives":
            record["drives"] = {}
            if hub:                # only this car's backups
                await hass.async_add_executor_job(delete_backups, car_dir(hass, hub.entry.entry_id))
                await hub.async_refresh_backups()
            else:                  # still linking: done when its entry starts
                record["forget"] = True
                record.pop("backup", None)
        elif action == "unlink":
            record.update(new_record(), status=record["status"])
        else:
            return error(404, "unknown")
        if hub:
            hub.changed()
        return web.json_response(answer)


def backup_dir(hass: HomeAssistant) -> Path:
    """Holds a folder per car. Backups directly in it are from before 0.4.2: nothing says which car sent them."""
    return Path(hass.config.path("kilowatch_backups"))


def car_dir(hass: HomeAssistant, entry_id: str) -> Path:
    return backup_dir(hass) / entry_id


def newest_first(paths) -> list[Path]:
    return sorted((p for p in paths if p.stem.isdecimal()), key=lambda p: int(p.stem), reverse=True)


def list_backups(folder: Path) -> list[Path]:
    """The backups of one car."""
    return newest_first(folder.glob("*.zip"))


def list_all_backups(root: Path) -> list[Path]:
    """The backups of every car, removed ones included, and those from before 0.4.2."""
    return newest_first([*root.glob("*.zip"), *root.glob("*/*.zip")])


def find_backup(root: Path, backup_id: str) -> Path | None:
    return next((p for p in list_all_backups(root) if int(p.stem) == int(backup_id)), None)


def restorable(root: Path, folder: Path) -> list[Path]:
    """The car restores the first one: its own if it has any, else one from before it was linked again."""
    return list_backups(folder) or list_all_backups(root)


def delete_backups(folder: Path) -> None:
    for path in list_backups(folder):
        path.unlink()


def delete_all_backups(root: Path) -> None:
    for path in list_all_backups(root):
        path.unlink()


def save_backup(folder: Path, data: bytes) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    backup_id = time.time_ns() // 1_000_000
    while find_backup(folder.parent, str(backup_id)):      # an id is unique across cars
        backup_id += 1
    (folder / f"{backup_id}.zip").write_bytes(data)
    for old in list_backups(folder)[KEEP_BACKUPS:]:
        old.unlink()


async def take_backup(hass: HomeAssistant, request: web.Request, record: dict, hub: ServerHub | None) -> web.Response:
    if (request.content_length or 0) > MAX_BACKUP:
        return error(413, "too large")
    data = await request.read()
    if len(data) > MAX_BACKUP or not zipfile.is_zipfile(io.BytesIO(data)):
        return error(400, "not a whole backup")
    if hub:
        await hass.async_add_executor_job(save_backup, car_dir(hass, hub.entry.entry_id), data)
        await hub.async_refresh_backups()
    else:                          # still linking: written when its entry starts
        record["backup"] = data
    return web.json_response({"size": len(data)})


class BackupsView(HomeAssistantView):
    url = f"{BASE_PATH}/api/car/backups"
    name = "api:kilowatch:backups"
    requires_auth = False

    async def get(self, request: web.Request) -> web.Response:
        hass = request.app["hass"]
        record, hub = find_car(request)
        if record is None:
            return refuse(hass)
        root = backup_dir(hass)
        if hub:
            paths = await hass.async_add_executor_job(restorable, root, car_dir(hass, hub.entry.entry_id))
        else:
            paths = await hass.async_add_executor_job(list_all_backups, root)
        return web.json_response({"backups": [
            {"id": int(p.stem), "created": int(p.stem) // 1000, "name": panel.car_name(hass, root, p)}
            for p in paths[:20]
        ]})


class BackupView(HomeAssistantView):
    url = f"{BASE_PATH}/api/car/backup/{{backup_id:\\d+}}"
    name = "api:kilowatch:backup"
    requires_auth = False

    async def get(self, request: web.Request, backup_id: str) -> web.StreamResponse:
        if find_car(request)[0] is None:
            return refuse(request.app["hass"])
        hass = request.app["hass"]
        path = await hass.async_add_executor_job(find_backup, backup_dir(hass), backup_id)
        if path is None:
            return error(404, "no such backup")
        return web.FileResponse(path)
