"""Local Betta Neo integration; no cloud account or SDK is used."""

import json
from pathlib import Path

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, EVENT_HOMEASSISTANT_STOP, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv

from .const import CONF_LOCAL_KEY, DOMAIN, PLATFORMS
from .coordinator import BettaCoordinator
from .lan import BettaGateway

type BettaConfigEntry = ConfigEntry[BettaCoordinator]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)
CARD = Path(__file__).parent / "frontend" / "betta-remote-card.js"
CARD_URL = f"/{DOMAIN}/betta-remote-card.js"


async def async_setup(hass: HomeAssistant, config) -> bool:
    """Serve the hold-to-turn remote card; no-op where HA has no frontend."""
    if "frontend" not in hass.config.components or hass.http is None:
        return True
    from homeassistant.components.frontend import add_extra_js_url
    from homeassistant.components.http import StaticPathConfig

    manifest = await hass.async_add_executor_job(
        (Path(__file__).parent / "manifest.json").read_text
    )
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD), cache_headers=False)]
    )
    add_extra_js_url(hass, f"{CARD_URL}?v={json.loads(manifest)['version']}")
    return True


async def async_setup_entry(hass: HomeAssistant, entry: BettaConfigEntry) -> bool:
    client = BettaGateway(
        entry.data[CONF_HOST], entry.data[CONF_LOCAL_KEY], persistent=True
    )
    coordinator = BettaCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    async def shutdown(event):
        await client.close()

    entry.async_on_unload(
        hass.bus.async_listen_once(EVENT_HOMEASSISTANT_STOP, shutdown)
    )
    await hass.config_entries.async_forward_entry_setups(
        entry, [Platform(p) for p in PLATFORMS]
    )
    return True


async def async_unload_entry(hass: HomeAssistant, entry: BettaConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(
        entry, [Platform(p) for p in PLATFORMS]
    )
    if unloaded:
        await entry.runtime_data.client.close()
    return unloaded
