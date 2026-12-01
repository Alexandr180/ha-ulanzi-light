"""dawn / dusk / plant scenes for Ulanzi lights.

A scene runs as a background task that ramps brightness and colour
temperature in fine steps — one per 1 % of brightness and per 100 K of
temperature, each going through the shared device link (which reconnects
as needed). Starting a new scene for the same light cancels the running
one, and any manual control of the light stops it too.
"""

from __future__ import annotations

import asyncio
import logging

import voluptuous as vol

import homeassistant.helpers.config_validation as cv
from homeassistant.const import (
    ATTR_ENTITY_ID,
    STATE_UNAVAILABLE,
    STATE_UNKNOWN,
)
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
BRIGHTNESS_STEP = 1  # one ramp step per 1 % of brightness
KELVIN_STEP = 100  # one ramp step per 100 K of colour temperature

DAWN_PCT = 50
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
        # No defaults here: an absent value falls back to the configured
        # target helpers (options), then to 50 % / 4500 K in _scene_dawn.
        vol.Optional(CONF_BRIGHTNESS): _PCT,
        vol.Optional(CONF_KELVIN): _KELVIN,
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


async def _helper_number(hass: HomeAssistant, entity_id: str | None) -> float | None:
    """The current value of an input_number helper (options).

    None when the option is empty, the entity does not exist or is
    unavailable, or its state is not a number.
    """
    if not entity_id:
        return None
    state = hass.states.async_get(entity_id)
    if state is None or state.state in (STATE_UNAVAILABLE, STATE_UNKNOWN):
        _LOGGER.warning("Target helper %s is not available", entity_id)
        return None
    try:
        return float(state.state)
    except (TypeError, ValueError):
        _LOGGER.warning("Target helper %s does not hold a number", entity_id)
        return None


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
    """Ramp from the start state to the end state over `seconds`.

    One step per 1 % of brightness (or per 100 K when the brightness is
    not moving); the whole ramp takes `seconds`.
    """
    end_pct = max(1, min(100, int(end_pct)))
    end_k = max(MIN_KELVIN, min(MAX_KELVIN, int(end_k)))
    start_pct = max(1, min(100, int(start_pct)))
    start_k = max(MIN_KELVIN, min(MAX_KELVIN, int(start_k)))
    steps = max(
        1,
        max(
            abs(end_pct - start_pct) // BRIGHTNESS_STEP,
            abs(end_k - start_k) // KELVIN_STEP,
        ),
    )
    interval = max(0.5, seconds / steps)
    _LOGGER.info(
        "%s: %s%%/%sK -> %s%%/%sK over %ss (%s steps)",
        name, start_pct, start_k, end_pct, end_k, seconds, steps,
    )
    if power_on:
        # The lamp remembers its last brightness and would light up there if
        # switched on first. It accepts brightness/colour while off, but
        # only honours them once it has confirmed them - so send the
        # starting state (1% - nearly dark) and poll until the lamp reports
        # it back, and only then power it on.
        confirmed = False
        for _attempt in range(10):
            await dev.send(
                cmd_brightness(start_pct), cmd_color_temp(start_k),
                query=False,
            )
            await asyncio.sleep(0.3)
            status = await dev.send()  # query only
            if status is not None and status.brightness_pct == start_pct:
                confirmed = True
                break
        if not confirmed:
            _LOGGER.warning(
                "%s: lamp did not confirm %s%% while off; powering on "
                "anyway (the ramp will settle the state)",
                name, start_pct,
            )
        await asyncio.sleep(0.5)
        await dev.send(CMD_ON)
    for i in range(1, steps + 1):
        f = i / steps
        pct = max(1, min(100, int(round(start_pct + (end_pct - start_pct) * f))))
        k = max(
            MIN_KELVIN,
            min(
                MAX_KELVIN,
                int(round((start_k + (end_k - start_k) * f) / KELVIN_STEP))
                * KELVIN_STEP,
            ),
        )
        await dev.send(cmd_brightness(pct), cmd_color_temp(k))
        if i < steps:
            await asyncio.sleep(interval)


async def _scene_dawn(dev: UlanziDevice, data: dict) -> None:
    """Fade from dim and warm up to the target brightness/temperature.

    The target comes from the service call; when it is not given (the
    light card's "dawn" effect, or a button without parameters), from
    the target helpers configured in the options; then from the built-in
    50 % / 4500 K.
    """
    end_pct = data.get(CONF_BRIGHTNESS)
    if end_pct is None:
        val = await _helper_number(dev.hass, dev.target_brightness_entity)
        end_pct = int(val) if val is not None else DAWN_PCT
    end_k = data.get(CONF_KELVIN)
    if end_k is None:
        val = await _helper_number(dev.hass, dev.target_temperature_entity)
        end_k = int(val) if val is not None else DAWN_KELVIN

    st = dev.status
    if st is not None and st.is_on:
        start_pct, start_k, power_on = st.brightness_pct, st.kelvin, False
    else:
        start_pct, start_k, power_on = 1, DUSK_KELVIN, True
    await _ramp(
        dev, dev.name,
        start_pct, start_k,
        end_pct, end_k,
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


async def _start(hass: HomeAssistant, scene: str, data: dict) -> None:
    for entry in _entries_for(hass, data):
        dev = entry.runtime_data
        if scene == "dawn":
            coro = _scene_dawn(dev, data)
        elif scene == "dusk":
            coro = _scene_dusk(dev, data)
        else:
            coro = _scene_plant(dev, data)
        # scene_start cancels the scene that is running for this light
        # (dawn vs dusk) or stops it (plant / manual control).
        dev.scene_start(hass, coro, f"ulanzi_{scene}")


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
