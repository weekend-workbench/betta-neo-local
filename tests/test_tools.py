"""Exploration tools use local data and the existing independent fake gateway."""

import argparse
import json
from unittest.mock import patch

import pytest

from tests.test_lan import gateway
from tools import gateway as cli
from tools.common import changes, filtered, schema_by_id, snapshot
from tools.data import validate


def test_model_filter_diff_and_reconstruction(tmp_path):
    assert len(schema_by_id()) == 35
    assert filtered({"111": 8, "114": "private"}) == {"111": 8}
    delta = changes({"111": 8, "114": "private"}, {"111": 9})
    assert set(delta) == {"111"}
    path = tmp_path / "capture.jsonl"
    path.write_text(
        json.dumps({"kind": "baseline", "dps": {"111": 8}})
        + "\n"
        + json.dumps({"kind": "changes", "changes": delta})
        + "\n"
    )
    assert snapshot(path) == {"111": 9}
    assert validate({"111": 9, "122": "smart"}) == []
    assert validate({"111": True})[0]["issue"] == "declared_type_mismatch"
    assert validate({"111": 101})[0]["issue"] == "outside_declared_range"
    assert validate({"122": "mop"})[0]["issue"] == "outside_declared_enum"
    removed = changes({"111": 8}, {})
    assert removed["111"]["after_present"] is False


@pytest.mark.asyncio
async def test_cli_capture_control_watch_and_close(tmp_path):
    async with gateway() as (client, state, _, _):
        client.persistent = True
        config = tmp_path / "device.json"
        config.write_text(
            json.dumps(
                {
                    "host": "test.invalid",
                    "protocol": "3.4",
                    "local_key": "0123456789abcdef",
                }
            )
        )
        output = tmp_path / "capture.jsonl"
        args = argparse.Namespace(
            config=config,
            output=output,
            quiet=True,
            action="set",
            apply=True,
            dp="123",
            value='"running"',
        )
        with patch.object(cli.lan, "BettaGateway", return_value=client):
            await cli.run(args)
            assert state["123"] == "running"
            assert client._cached_session is None
            assert snapshot(output)["123"] == "running"
            assert output.stat().st_mode & 0o777 == 0o600
            args.action = "watch"
            args.seconds = 0.01
            args.interval = 1
            args.label = "synthetic-watch"
            await cli.run(args)
            assert client._cached_session is None


@pytest.mark.asyncio
async def test_write_gate_precedes_connection():
    args = argparse.Namespace(action="stop", apply=False)
    with patch.object(cli.lan, "BettaGateway") as constructor:
        with pytest.raises(ValueError, match="--apply"):
            await cli.run(args)
        constructor.assert_not_called()


def test_public_udp_decoder_plain_and_encrypted_without_real_listener():
    from tools.common import lan
    from tools.discovery import UDP_KEY, decode_datagram

    plain = b'{"gwId":"synthetic-device","version":"3.4"}'
    assert decode_datagram(plain)["version"] == "3.4"
    assert decode_datagram(lan._aes(UDP_KEY, plain))["gwId"] == "synthetic-device"
    assert decode_datagram(b"not a Tuya payload") is None
