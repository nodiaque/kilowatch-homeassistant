"""The sidebar page and what it needs, for when Home Assistant is the server."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from pathlib import Path

from aiohttp import web
import voluptuous as vol

from homeassistant.components import frontend, panel_custom, websocket_api
from homeassistant.components.http import HomeAssistantView, StaticPathConfig
from homeassistant.core import HomeAssistant, callback

from .const import BASE_PATH, DOMAIN

SCRIPT = f"{BASE_PATH}/panel.js"
ICON = f"{BASE_PATH}/icon.png"


async def async_show(hass: HomeAssistant) -> None:
    from .server import state

    shared = state(hass)
    if not shared.get("panel_ready"):
        shared["panel_ready"] = True
        here = Path(__file__).parent
        await hass.http.async_register_static_paths([
            StaticPathConfig(SCRIPT, str(here / "frontend" / "kilowatch-panel.js"), False),
            StaticPathConfig(ICON, str(here / "brand" / "icon.png"), True),
        ])
        hass.http.register_view(DownloadView())
        websocket_api.async_register_command(hass, ws_backups)
        websocket_api.async_register_command(hass, ws_delete_backups)
    if DOMAIN not in hass.data.get(frontend.DATA_PANELS, {}):
        await panel_custom.async_register_panel(
            hass, frontend_url_path=DOMAIN, webcomponent_name="kilowatch-panel",
            module_url=f"{SCRIPT}?v=0.4.2", sidebar_title="Kilowatch",
            sidebar_icon="mdi:ev-station", require_admin=True, config={})


@callback
def async_hide(hass: HomeAssistant) -> None:
    frontend.async_remove_panel(hass, DOMAIN, warn_if_unknown=False)


def read_backups(find: Callable[[Path], list[Path]], folder: Path) -> list[dict]:
    return [{"id": p.stem, "folder": p.parent.name, "size": p.stat().st_size,
             "created": datetime.fromtimestamp(int(p.stem) / 1000, timezone.utc).isoformat()}
            for p in find(folder)]


@callback
def car_name(hass: HomeAssistant, root: Path, backup: Path) -> str:
    if backup.parent == root:
        return "Before 0.4.2"
    entry = hass.config_entries.async_get_entry(backup.parent.name)
    return entry.title if entry else "Removed car"


@websocket_api.websocket_command({vol.Required("type"): "kilowatch/backups"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_backups(hass, connection, msg) -> None:
    from .server import backup_dir, list_all_backups

    root = backup_dir(hass)
    backups = await hass.async_add_executor_job(read_backups, list_all_backups, root)
    for backup in backups:
        folder = backup.pop("folder")
        backup["car"] = car_name(hass, root, (root if folder == root.name else root / folder) / backup["id"])
    connection.send_result(msg["id"], {"backups": backups})


@websocket_api.websocket_command({vol.Required("type"): "kilowatch/delete_backups"})
@websocket_api.require_admin
@websocket_api.async_response
async def ws_delete_backups(hass, connection, msg) -> None:
    from .server import backup_dir, delete_all_backups, state

    await hass.async_add_executor_job(delete_all_backups, backup_dir(hass))
    for hub in list(state(hass)["hubs"].values()):
        await hub.async_refresh_backups()
    connection.send_result(msg["id"])


class DownloadView(HomeAssistantView):
    url = f"{BASE_PATH}/download/{{backup_id:\\d+}}"
    name = "api:kilowatch:download"

    async def get(self, request: web.Request, backup_id: str) -> web.StreamResponse:
        from .server import backup_dir, find_backup

        if not request["hass_user"].is_admin:       # a backup holds places and settings
            return web.Response(status=403)
        hass = request.app["hass"]
        path = await hass.async_add_executor_job(find_backup, backup_dir(hass), backup_id)
        if path is None:
            return web.Response(status=404)
        day = datetime.fromtimestamp(int(backup_id) / 1000, timezone.utc).strftime("%Y%m%d-%H%M")
        return web.FileResponse(path, headers={
            "Content-Disposition": f'attachment; filename="kilowatch-backup-{day}.zip"'})
