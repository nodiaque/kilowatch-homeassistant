from __future__ import annotations

from homeassistant.components.sensor import (
    SensorDeviceClass as DC,
    SensorEntity,
    SensorEntityDescription as Desc,
    SensorStateClass as SC,
)
from homeassistant.const import EntityCategory
from homeassistant.util import dt as dt_util

from .const import CONF_MODE, MODE_CLIENT, MODE_SERVER
from .entity import KilowatchEntity

M, T, TI = SC.MEASUREMENT, SC.TOTAL, SC.TOTAL_INCREASING
STATES = ["ac", "dc", "waiting", "done", "stopped", "v2l", "idle", "unplugged", "unknown"]
# units that depend on the car's settings: key -> the payload field that names them
UNIT_FROM = {"efficiency": "efficiency_unit", "last_drive_efficiency": "efficiency_unit",
             "range": "range_unit", "odometer": "range_unit",
             "month_drive_distance": "range_unit", "last_drive_distance": "range_unit"}


def s(key, name, unit=None, dc=None, sc=None, **kw):
    return Desc(key=key, name=name, native_unit_of_measurement=unit,
                device_class=dc, state_class=sc, **kw)


SENSORS = (
    s("battery", "Battery", "%", DC.BATTERY, M),
    s("state", "Charging state", dc=DC.ENUM, options=STATES),
    s("power_kw", "Charging power", "kW", DC.POWER, M),
    s("minutes_left", "Time to limit", "min", DC.DURATION),
    s("limit_ac", "AC charge limit", "%"),
    s("limit_dc", "DC charge limit", "%"),
    s("range", "Range", dc=DC.DISTANCE, sc=M),
    s("odometer", "Odometer", dc=DC.DISTANCE, sc=TI),
    s("session_kwh", "Energy this session", "kWh", DC.ENERGY, TI),
    s("last_session_end", "Last charge ended", dc=DC.TIMESTAMP),
    s("last_session_kwh", "Last charge energy", "kWh", DC.ENERGY),
    s("battery_temp_c", "Battery temperature (lowest cell)", "°C", DC.TEMPERATURE, M),
    s("outside_temp_c", "Outside temperature", "°C", DC.TEMPERATURE, M),
    s("battery_health", "Battery health", "%", sc=M),
    s("place", "Place"),
    s("precondition", "Preconditioning"),
    s("full_charge", "Full charge"),
    s("full_charge_back", "Limits after full charge"),
    s("month_kwh", "Energy this month", "kWh", DC.ENERGY, TI),
    s("month_cost", "Charging cost this month", dc=DC.MONETARY, sc=T),
    s("month_free_kwh", "Free-hours energy this month", "kWh", DC.ENERGY, TI),
    s("efficiency", "Driving efficiency", sc=M),
    s("smart_charging", "Smart charging"),
    s("smart_start", "Smart charging starts", dc=DC.TIMESTAMP),
    s("smart_ready", "Smart charging ready by", dc=DC.TIMESTAMP),
    s("smart_limit", "Smart charging limit", "%"),
    s("next_trip_to", "Usual next trip"),
    s("next_trip_battery", "Battery for usual next trip", "%"),
    s("last_drive_end", "Last drive", dc=DC.TIMESTAMP),
    s("last_drive_from", "Last drive from"),
    s("last_drive_to", "Last drive to"),
    s("last_drive_distance", "Last drive distance", dc=DC.DISTANCE),
    s("last_drive_minutes", "Last drive time", "min", DC.DURATION),
    s("last_drive_kwh", "Last drive energy", "kWh", DC.ENERGY),
    s("last_drive_efficiency", "Last drive efficiency"),
    s("last_drive_cost", "Last drive cost", dc=DC.MONETARY),
    s("last_drive_vs_usual", "Last drive against usual", "%"),
    s("last_drive_driving", "Last drive, from how it was driven", "%"),
    s("last_drive_recovered_kwh", "Last drive energy recovered", "kWh", DC.ENERGY),
    s("month_drive_distance", "Driven this month", dc=DC.DISTANCE, sc=TI),
    s("month_drive_kwh", "Driving energy this month", "kWh", DC.ENERGY, TI),
    s("time", "Last update", dc=DC.TIMESTAMP, entity_category=EntityCategory.DIAGNOSTIC),
)


async def async_setup_entry(hass, entry, async_add_entities):
    mode = entry.data.get(CONF_MODE)
    # a Kilowatch server doesn't pass the last drive on
    async_add_entities(KilowatchSensor(entry, d) for d in SENSORS
                       if not (mode == MODE_CLIENT and d.key.startswith("last_drive_")))
    if mode == MODE_SERVER:
        async_add_entities([
            LastCommand(entry, Desc(key="last_command", name="Last request")),
            LastBackup(entry, Desc(key="last_backup", name="Last backup", device_class=DC.TIMESTAMP)),
        ])


class KilowatchSensor(KilowatchEntity, SensorEntity):
    @property
    def native_value(self):
        desc = self.entity_description
        value = self.data.get(desc.key)
        if value is None or value == "":
            return None
        if desc.device_class == DC.TIMESTAMP:
            return dt_util.utc_from_timestamp(value / 1000)
        if desc.device_class == DC.ENUM and value not in STATES:
            return None
        return value

    @property
    def native_unit_of_measurement(self):
        desc = self.entity_description
        if desc.device_class == DC.MONETARY:
            return self.hass.config.currency
        if desc.key in UNIT_FROM:
            return self.data.get(UNIT_FROM[desc.key])
        return desc.native_unit_of_measurement

    @property
    def extra_state_attributes(self):
        if self.entity_description.key == "power_kw":
            return {"estimated": self.data.get("power_estimated")}
        return None


class LastCommand(KilowatchEntity, SensorEntity):
    """A stop or resume waits until the car next checks in."""

    @property
    def native_value(self):
        cmd = self.hub.record["command"]
        return cmd["state"] if cmd else None

    @property
    def extra_state_attributes(self):
        cmd = self.hub.record["command"]
        return {"request": cmd["kind"], "answer": cmd["message"]} if cmd else None


class LastBackup(KilowatchEntity, SensorEntity):
    @property
    def native_value(self):
        return dt_util.parse_datetime(self.hub.backups[0]["created"]) if self.hub.backups else None

    @property
    def extra_state_attributes(self):
        return {"count": len(self.hub.backups)}
