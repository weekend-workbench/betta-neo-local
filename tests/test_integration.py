"""Exercise real HA config flow, entities, actions, availability and unload."""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest
import pytest_asyncio
from homeassistant import bootstrap, loader
from homeassistant.config_entries import ConfigEntries
from homeassistant.core import HomeAssistant

from custom_components.betta_neo.lan import AuthenticationError

DATA = {
    "106": False,
    "111": 8,
    "112": 170,
    "115": 0,
    "116": 6,
    "122": "continuous",
    "123": "paused",
    "131": True,
    "132": 24,
    "102": "1.0",
    "108": "1.0",
    "114": "never-publish-this",
    "120": "01021c025801",
}
INPUT = {
    "host": "test.invalid",
    "device_id": "test-gateway",
    "local_key": "0123456789abcdef",
}


@pytest_asyncio.fixture
async def hass(tmp_path):
    (tmp_path / "custom_components").symlink_to(
        Path("custom_components").resolve(), target_is_directory=True
    )
    h = HomeAssistant(str(tmp_path))
    loader.async_setup(h)
    h.config_entries = ConfigEntries(h, {})
    await bootstrap.async_load_base_functionality(h)
    try:
        yield h
    finally:
        await h.async_stop(force=True)


@pytest.mark.asyncio
async def test_setup_entities_commands_offline_and_unload(hass):
    client = AsyncMock()
    client.status.return_value = dict(DATA)
    client.set_dp.return_value = dict(DATA, **{"123": "running"})
    with (
        patch(
            "custom_components.betta_neo.config_flow.BettaGateway", return_value=client
        ),
        patch("custom_components.betta_neo.BettaGateway", return_value=client),
    ):
        form = await hass.config_entries.flow.async_init(
            "betta_neo", context={"source": "user"}
        )
        assert form["step_id"] == "user"
        result = await hass.config_entries.flow.async_configure(form["flow_id"], INPUT)
        assert result["type"] == "create_entry"
        await hass.async_block_till_done()
        entry = result["result"]
        states = {
            s.entity_id: s for s in hass.states.async_all() if "betta" in s.entity_id
        }
        assert len(states) == 19
        assert not any("nudge" in e for e in states)
        pool = next(
            s
            for s in states.values()
            if s.attributes.get("device_class") == "temperature"
        )
        assert float(pool.state) == 17
        battery = next(
            s for s in states.values() if "battery_remaining_runtime" in s.entity_id
        )
        assert float(battery.state) == 8
        assert battery.attributes["unit_of_measurement"] == "h"
        start = next(
            s.entity_id
            for s in states.values()
            if s.entity_id.startswith("button.") and s.entity_id.endswith("_start")
        )
        await hass.services.async_call(
            "button", "press", {"entity_id": start}, blocking=True
        )
        client.set_dp.assert_awaited_once_with("123", "running")
        limit = next(e for e in states if e.endswith("_drive_time_limit"))
        assert float(hass.states.get(limit).state) == 15
        remote = next(e for e in states if e.endswith("_remote_drive"))
        assert hass.states.get(remote).state == "stop"
        client.remote_drive.return_value = dict(DATA, **{"127": "forward_ok"})
        coordinator = entry.runtime_data
        coordinator.drive_limit = 0.05
        await hass.services.async_call(
            "select",
            "select_option",
            {"entity_id": remote, "option": "forward"},
            blocking=True,
        )
        client.remote_drive.assert_awaited_once_with("forward")
        assert hass.states.get(remote).state == "forward"
        client.remote_drive.return_value = dict(DATA, **{"127": "stop"})
        await asyncio.sleep(0.2)
        await hass.async_block_till_done()
        client.remote_drive.assert_awaited_with("stop")
        assert hass.states.get(remote).state == "stop"
        client.remote_turn.return_value = dict(DATA, **{"130": "left_ok"})
        with patch("custom_components.betta_neo.coordinator.TURN_WATCHDOG", 0.05):
            for _ in range(2):
                await hass.services.async_call(
                    "betta_neo",
                    "turn",
                    {"entity_id": remote, "direction": "left", "resend": False},
                    blocking=True,
                )
            assert client.remote_turn.await_count == 1
            assert hass.states.get(remote).attributes["turning"] == "left"
            await asyncio.sleep(0.2)
            await hass.async_block_till_done()
        client.remote_turn.assert_awaited_with("stop")
        assert hass.states.get(remote).attributes["turning"] is None
        start_time = next(
            s
            for s in states.values()
            if s.entity_id.startswith("time.")
            and s.entity_id.endswith("schedule_start")
        )
        assert start_time.state == "09:00:00"
        switch = next(
            s.entity_id for s in states.values() if s.entity_id.startswith("switch.")
        )
        client.update_first_schedule.return_value = dict(
            DATA, **{"120": "01021c025800"}
        )
        await hass.services.async_call(
            "switch", "turn_off", {"entity_id": switch}, blocking=True
        )
        client.update_first_schedule.assert_awaited_once_with(enabled=False)
        entry.runtime_data.async_set_updated_data(dict(DATA, **{"106": True}))
        await hass.async_block_till_done()
        assert hass.states.get(pool.entity_id).state == "unavailable"
        link = next(
            s.entity_id
            for s in states.values()
            if s.entity_id.endswith("skimmer_connection")
        )
        assert hass.states.get(link).state == "off"
        from custom_components.betta_neo.diagnostics import (
            async_get_config_entry_diagnostics,
        )

        diagnostics = await async_get_config_entry_diagnostics(hass, entry)
        assert "114" not in diagnostics["dps"]
        assert INPUT["local_key"] not in str(diagnostics)
        assert await hass.config_entries.async_unload(entry.entry_id)


@pytest.mark.asyncio
async def test_bad_key_and_unsupported_device_leave_form(hass):
    client = AsyncMock()
    client.status.side_effect = AuthenticationError("test")
    with patch(
        "custom_components.betta_neo.config_flow.BettaGateway", return_value=client
    ):
        form = await hass.config_entries.flow.async_init(
            "betta_neo", context={"source": "user"}
        )
        result = await hass.config_entries.flow.async_configure(form["flow_id"], INPUT)
        assert result["errors"] == {"base": "invalid_auth"}
        client.status.side_effect = None
        client.status.return_value = {"1": True}
        result = await hass.config_entries.flow.async_configure(form["flow_id"], INPUT)
        assert result["errors"] == {"base": "unsupported_device"}


@pytest.mark.asyncio
async def test_reauthentication_updates_key_and_reloads(hass):
    client = AsyncMock()
    client.status.return_value = dict(DATA)
    with (
        patch(
            "custom_components.betta_neo.config_flow.BettaGateway", return_value=client
        ),
        patch("custom_components.betta_neo.BettaGateway", return_value=client),
    ):
        form = await hass.config_entries.flow.async_init(
            "betta_neo", context={"source": "user"}
        )
        created = await hass.config_entries.flow.async_configure(form["flow_id"], INPUT)
        await hass.async_block_till_done()
        entry = created["result"]
        form = await hass.config_entries.flow.async_init(
            "betta_neo",
            context={"source": "reauth", "entry_id": entry.entry_id},
            data=entry.data,
        )
        assert form["step_id"] == "reauth_confirm"
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], {"local_key": "abcdef0123456789"}
        )
        assert result["type"] == "abort" and result["reason"] == "reauth_successful"
        assert entry.data["local_key"] == "abcdef0123456789"
        await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_reconfigure_changes_host_and_reloads(hass):
    client = AsyncMock()
    client.status.return_value = dict(DATA)
    with (
        patch(
            "custom_components.betta_neo.config_flow.BettaGateway", return_value=client
        ),
        patch("custom_components.betta_neo.BettaGateway", return_value=client),
    ):
        form = await hass.config_entries.flow.async_init(
            "betta_neo", context={"source": "user"}
        )
        created = await hass.config_entries.flow.async_configure(form["flow_id"], INPUT)
        await hass.async_block_till_done()
        entry = created["result"]
        form = await hass.config_entries.flow.async_init(
            "betta_neo", context={"source": "reconfigure", "entry_id": entry.entry_id}
        )
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], {"host": "new.invalid"}
        )
        assert (
            result["type"] == "abort" and result["reason"] == "reconfigure_successful"
        )
        assert entry.data["host"] == "new.invalid"
        assert entry.data["local_key"] == INPUT["local_key"]
        await hass.async_block_till_done()


@pytest.mark.asyncio
async def test_reconfigure_replaces_key_after_successful_read(hass):
    client = AsyncMock()
    client.status.return_value = dict(DATA)
    with (
        patch(
            "custom_components.betta_neo.config_flow.BettaGateway", return_value=client
        ) as flow_gateway,
        patch("custom_components.betta_neo.BettaGateway", return_value=client),
    ):
        form = await hass.config_entries.flow.async_init(
            "betta_neo", context={"source": "user"}
        )
        created = await hass.config_entries.flow.async_configure(form["flow_id"], INPUT)
        await hass.async_block_till_done()
        entry = created["result"]
        form = await hass.config_entries.flow.async_init(
            "betta_neo", context={"source": "reconfigure", "entry_id": entry.entry_id}
        )
        result = await hass.config_entries.flow.async_configure(
            form["flow_id"], {"host": INPUT["host"], "local_key": "fedcba9876543210"}
        )
        assert (
            result["type"] == "abort" and result["reason"] == "reconfigure_successful"
        )
        assert flow_gateway.call_args.args == (INPUT["host"], "fedcba9876543210")
        assert entry.data["local_key"] == "fedcba9876543210"
        await hass.async_block_till_done()
