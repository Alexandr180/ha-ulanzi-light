"""dawn / dusk / plant scenes for Ulanzi lights.

A scene runs as a background task that ramps brightness and colour
temperature in steps: one command pair per step, each going through the
shared device link (which reconnects as needed). Starting a new scene
for the same light cancels the running one.
"""

from __future__ import annotations

import asyncio
import logging

import voluptuous as vol

import homeassistant.helpers.config_validation as cv
from homeassistant.const import ATTR_ENTITY_ID
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import entity_registry as er

from .const import (
    CMD_OFF,
    CMD_ON,
    DOMAIN,
    MAX_KELVIN,
    MIN_KELVIN,
    cmd_brightness,
    cmd_color_temp,
)
from .device import UlanziDevice

_LOGGER = logging.getLogger(__name__)

CONF_MODE = "mode"
CONF_SECONDS = "seconds"
CONF_ENABLED = "enabled"
CONF_BRIGHTNESS = "brightness"
CONF_KELVIN = "color_temp_kelvin"

MODE_FAST = "fast"
MODE_SLOW = "slow"
FAST_SECONDS = 300  # 5 minutes
SLOW_SECONDS = 1200  # 20 minutes
STEP_SECONDS = 15  # one command pair per step

DAWN_KELVIN = 4500
DUSK_PCT = 8
DUSK_KELVIN = 2700
PLANT_PCT = 100
PLANT_KELVIN = 6500

_MODE = vol.In([MODE_FAST, MODE_SLOW])
_PCT = vol.All(vol.Coerce(int), vol.Range(1, 100))
_KELVIN = vol.All(vol.Coerce(int), vol.Range(MIN_KELVIN, MAX_KELVIN))
_SECONDS = vol.All(vol.Coerce(float), vol.Range(10, 3600))

SCHEMA_DAWN = vol.Schema(
    {
        vol.Optional(ATTR_ENTITY_ID): cv.entity_ids,
        vol.Optional(CONF_MODE, default=MODE_SLOW): _MODE,
        vol.Optional(CONF_SECONDS): _SECONDS,
        vol.Optional(CONF_BRIGHTNESS, default=100): _PCT,
        vol.Optional(CONF_KELVIN, default=DAWN_KELVIN): _KELVIN,
    }
)

SCHEMA_DUSK = vol.Schema(
    {
        vol.Optional(ATTR_ENTITY_ID): cv.entity_ids,
        vol.Optional(CONF_MODE, default=MODE_SLOW): _MODE,
        vol.Optional(CONF_SECONDS): _SECONDS,
    }
)

SCHEMA_PLANT = vol.Schema(
    {
        vol.Optional(ATTR_ENTITY_ID): cv.entity_ids,
        vol.Optional(CONF_ENABLED, default=True): vol.Coerce(bool),
        vol.Optional(CONF_BRIGHTNESS, default=PLANT_PCT): _PCT,
        vol.Optional(CONF_KELVIN, default=PLANT_KELVIN): _KELVIN,
    }
)


def _seconds(data: dict) -> float:
    if CONF_SECONDS in data:
        return float(data[CONF_SECONDS])
    return FAST_SECONDS if data[CONF_MODE] == MODE_FAST else SLOW_SECONDS


async def _ramp(
    dev: UlanziDevice,
    name: str,
    start_pct: int,
    start_k: int,
    end_pct: int,
    end_k: int,
    seconds: float,
    power_on: bool,
) -> None:
    """Ramp from the start state to the end state over `seconds`."""
    steps = max(2, round(seconds / STEP_SECONDS))
    _LOGGER.info(
        "%s: %s%%/%sK -> %s%%/%sK over %ss (%s steps)",
        name, start_pct, start_k, end_pct, end_k, seconds, steps,
    )
    for i in range(1, steps + 1):
        f = i / steps
        pct = int(round(start_pct + (end_pct - start_pct) * f))
        k = int(round(start_k + (end_k - start_k) * f))
        packets = [CMD_ON] if (power_on and i == 1) else []
        packets += [cmd_brightness(pct), cmd_color_temp(k)]
        await dev.send(*packets)
        if i < steps:
            await asyncio.sleep(STEP_SECONDS)


async def _scene_dawn(dev: UlanziDevice, data: dict) -> None:
    """Fade from dim and warm up to the target brightness/temperature."""
    st = dev.status
    if st is not None and st.is_on:
        start_pct, start_k, power_on = st.brightness_pct, st.kelvin, False
    else:
        start_pct, start_k, power_on = 10, DUSK_KELVIN, True
    await _ramp(
        dev, dev.name,
        start_pct, start_k,
        data.get(CONF_BRIGHTNESS, 100), data.get(CONF_KELVIN, DAWN_KELVIN),
        _seconds(data), power_on,
    )


async def _scene_dusk(dev: UlanziDevice, data: dict) -> None:
    """Fade to dim and warm, then switch off."""
    st = dev.status
    if st is None or not st.is_on:
        await dev.send(CMD_OFF)
        return
    await _ramp(
        dev, dev.name,
        st.brightness_pct, st.kelvin,
        DUSK_PCT, DUSK_KELVIN,
        _seconds(data), False,
    )
    await dev.send(CMD_OFF)


async def _scene_plant(dev: UlanziDevice, data: dict) -> None:
    """Full brightness at the growth temperature, or off."""
    if data.get(CONF_ENABLED, True):
        await dev.send(
            CMD_ON,
            cmd_brightness(data.get(CONF_BRIGHTNESS, PLANT_PCT)),
            cmd_color_temp(data.get(CONF_KELVIN, PLANT_KELVIN)),
        )
    else:
        await dev.send(CMD_OFF)


def _entries_for(hass: HomeAssistant, data: dict):
    """Config entries to act on: all, or only the ones of the given entities."""
    entries = hass.config_entries.async_entries(DOMAIN)
    if not entries:
        raise ServiceValidationError("No Ulanzi light configured")
    entity_ids = data.get(ATTR_ENTITY_ID)
    if not entity_ids:
        return entries
    reg = er.async_get(hass)
    wanted: set[str] = set()
    for eid in entity_ids:
        entry_data = reg.async_get(eid)
        if entry_data is None:
            raise ServiceValidationError(f"Unknown entity {eid}")
        wanted.add(entry_data.config_entry_id)
    selected = [e for e in entries if e.entry_id in wanted]
    if not selected:
        raise ServiceValidationError("The entity does not belong to a Ulanzi light")
    return selected


def _set_task(hass: HomeAssistant, entry_id: str, task: asyncio.Task) -> None:
    tasks = hass.data[DOMAIN]["tasks"]
    old = tasks.get(entry_id)
    if old is not None and not old.done():
        old.cancel()
    tasks[entry_id] = task


def _unset_task(hass: HomeAssistant, entry_id: str, task: asyncio.Task) -> None:
    tasks = hass.data[DOMAIN]["tasks"]
    if tasks.get(entry_id) is task:
        tasks.pop(entry_id, None)


async def _start(hass: HomeAssistant, scene: str, data: dict) -> None:
    hass.data.setdefault(DOMAIN, {}).setdefault("tasks", {})
    for entry in _entries_for(hass, data):
        dev = entry.runtime_data
        if scene == "dawn":
            coro = _scene_dawn(dev, data)
        elif scene == "dusk":
            coro = _scene_dusk(dev, data)
        else:
            coro = _scene_plant(dev, data)
        task = hass.async_create_background_task(coro, name=f"ulanzi_{scene}")
        _set_task(hass, entry.entry_id, task)
        task.add_done_callback(lambda t, eid=entry.entry_id: _unset_task(hass, eid, t))


async def async_setup_scenes(hass: HomeAssistant) -> None:
    """Register the dawn/dusk/plant services (called once at startup)."""

    async def _dawn(call) -> None:
        await _start(hass, "dawn", call.data)

    async def _dusk(call) -> None:
        await _start(hass, "dusk", call.data)

    async def _plant(call) -> None:
        await _start(hass, "plant", call.data)

    hass.services.async_register(DOMAIN, "dawn", _dawn, schema=SCHEMA_DAWN)
    hass.services.async_register(DOMAIN, "dusk", _dusk, schema=SCHEMA_DUSK)
    hass.services.async_register(DOMAIN, "plant", _plant, schema=SCHEMA_PLANT)
    _LOGGER.info("Ulanzi Light: scenes dawn/dusk/plant registered")
