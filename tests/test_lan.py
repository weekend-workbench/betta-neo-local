"""Protocol and failure tests against an independent in-process TCP gateway."""

import asyncio
import hmac
import json
import struct
from contextlib import asynccontextmanager

import pytest
from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from custom_components.betta_neo.lan import (
    AuthenticationError,
    BettaGateway,
    CommandNotConfirmed,
    GatewayError,
    ProtocolError,
    decode_frame,
)

KEY = b"0123456789abcdef"


def crypt(data, key, decrypt=False, padded=True):
    if padded and not decrypt:
        p = padding.PKCS7(128).padder()
        data = p.update(data) + p.finalize()
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    operation = cipher.decryptor() if decrypt else cipher.encryptor()
    result = operation.update(data) + operation.finalize()
    if padded and decrypt:
        p = padding.PKCS7(128).unpadder()
        result = p.update(result) + p.finalize()
    return result


def reply(command, payload, key, sequence=400, retcode=0):
    body = struct.pack(">I", retcode) + (crypt(payload, key) if payload else b"")
    raw = struct.pack(">4I", 0x55AA, sequence, command, len(body) + 36) + body
    return raw + hmac.digest(key, raw, "sha256") + bytes.fromhex("0000aa55")


@asynccontextmanager
async def gateway(*, apply=True, bad_auth=False, stall=False):
    state = {
        "106": False,
        "111": 8,
        "112": 170,
        "122": "continuous",
        "123": "paused",
        "127": "stop",
        "129": True,
        "130": "right_ok",
    }
    seen = []
    connections = []
    tasks = set()

    async def serve(reader, writer):
        tasks.add(asyncio.current_task())
        connections.append(writer)
        key = KEY
        nonce = None
        remote = b"devnonce01234567"
        try:
            while True:
                header = await reader.readexactly(16)
                _, _, cmd, length = struct.unpack(">4I", header)
                body = await reader.readexactly(length)
                assert hmac.compare_digest(
                    hmac.digest(key, header + body[:-36], "sha256"), body[-36:-4]
                )
                data = crypt(body[:-36], key, decrypt=True)
                if data.startswith(b"3.4"):
                    data = data[15:]
                seen.append(cmd)
                if cmd == 3:
                    nonce = data
                    proof = hmac.digest(KEY, nonce, "sha256")
                    if bad_auth:
                        proof = bytes(32)
                    raw = reply(4, remote + proof, KEY)
                    # Deliberately fragment a header and payload across writes.
                    for chunk in (raw[:5], raw[5:23], raw[23:]):
                        writer.write(chunk)
                        await writer.drain()
                        await asyncio.sleep(0)
                elif cmd == 5:
                    assert data == hmac.digest(KEY, remote, "sha256")
                    key = crypt(
                        bytes(a ^ b for a, b in zip(nonce, remote)), KEY, padded=False
                    )
                elif cmd == 16:
                    assert data == b"{}"
                    if not stall:
                        writer.write(
                            reply(16, json.dumps({"dps": state}).encode(), key)
                        )
                        await writer.drain()
                elif cmd == 13:
                    message = json.loads(data)
                    assert message["protocol"] == 5
                    assert isinstance(message["t"], int)
                    if apply:
                        state.update(message["data"]["dps"])
                    writer.write(reply(13, b"", key))
                    writer.write(reply(8, b'{"dps":{"115":0}}', key))
                    await writer.drain()
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            writer.close()
            await writer.wait_closed()
            tasks.discard(asyncio.current_task())

    server = await asyncio.start_server(serve, "127.0.0.1", 0)
    client = BettaGateway(
        "127.0.0.1", KEY.decode(), port=server.sockets[0].getsockname()[1], timeout=3
    )
    try:
        yield client, state, seen, connections
    finally:
        await client.close()
        server.close()
        await server.wait_closed()
        for writer in connections:
            writer.close()
        if tasks:
            await asyncio.gather(*list(tasks), return_exceptions=True)


@pytest.mark.asyncio
async def test_fresh_sessions_fragmented_frames_and_serialization():
    async with gateway() as (client, state, seen, connections):
        results = await asyncio.gather(client.status(), client.status())
        assert results == [state, state]
        assert seen == [3, 5, 16, 3, 5, 16]
        assert len(connections) == 2


@pytest.mark.asyncio
async def test_persistent_session_is_reused_and_closed():
    async with gateway() as (client, state, seen, connections):
        client.persistent = True
        assert await client.status() == state
        assert await client.status() == state
        assert seen == [3, 5, 16, 16] and len(connections) == 1
        await client.close()
        assert client._cached_session is None and client._heartbeat_task is None
        assert await client.status() == state
        assert len(connections) == 2


@pytest.mark.asyncio
async def test_control_requires_readback_and_ignores_push_partial():
    async with gateway() as (client, _, _, _):
        state = await client.set_dp("122", "smart")
        assert state["122"] == "smart"
        assert state["111"] == 8


@pytest.mark.asyncio
async def test_unconfirmed_command_is_not_reported_as_success():
    async with gateway(apply=False) as (client, state, seen, _):
        with pytest.raises(CommandNotConfirmed):
            await client.set_dp("122", "smart")
        assert state["122"] == "continuous"
        assert seen.count(13) == 1


@pytest.mark.asyncio
async def test_bad_nonce_and_timeout_close_connection():
    async with gateway(bad_auth=True) as (client, _, _, _):
        with pytest.raises(AuthenticationError):
            await client.status()
    async with gateway(stall=True) as (client, _, _, _):
        client.timeout = 0.1
        with pytest.raises(GatewayError):
            await client.status()


@pytest.mark.asyncio
async def test_reset_pairing_identity_and_invalid_values_never_connect():
    client = BettaGateway("test.invalid", KEY.decode())
    for dp, value in [
        ("119", True),
        ("114", "private"),
        ("122", "chargego"),
        ("126", 1),
    ]:
        with pytest.raises(ValueError):
            await client.set_dp(dp, value)


@pytest.mark.asyncio
async def test_offline_skimmer_never_receives_control():
    async with gateway() as (client, state, seen, _):
        state["106"] = True
        with pytest.raises(GatewayError):
            await client.set_dp("123", "running")
        assert 13 not in seen


@pytest.mark.asyncio
async def test_nudge_transmits_latched_direction_stops_and_restores_remote_mode():
    async with gateway() as (client, state, seen, _):
        result = await client.jog("right", duration=0.1)
        assert result["127"] == "stop" and result["129"] is True
        assert seen.count(13) == 5
        assert state["123"] == "paused"


@pytest.mark.asyncio
async def test_cancelled_nudge_still_stops_and_restores_remote_mode():
    async with gateway() as (client, state, _, _):
        task = asyncio.create_task(client.jog("forward", duration=2))
        async with asyncio.timeout(2):
            while state["127"] != "forward_ok":
                await asyncio.sleep(0.01)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        assert state["127"] == "stop" and state["129"] is True


@pytest.mark.asyncio
async def test_stop_includes_remote_propulsion():
    async with gateway() as (client, state, _, _):
        state.update({"129": False, "127": "forward_ok", "123": "running"})
        result = await client.stop()
        assert result["127"] == "stop" and result["123"] == "stop"


def test_tampered_frame_footer_retcode_and_length_rejected():
    raw = reply(16, b'{"dps":{"111":8}}', KEY)
    assert decode_frame(raw, KEY)[0] == 16
    for offset in (24, len(raw) - 5):
        changed = bytearray(raw)
        changed[offset] ^= 1
        with pytest.raises(AuthenticationError):
            decode_frame(bytes(changed), KEY)
    with pytest.raises(ProtocolError):
        decode_frame(raw[:-1], KEY)
    with pytest.raises(ProtocolError):
        decode_frame(reply(16, b"", KEY, retcode=1), KEY)


@pytest.mark.asyncio
async def test_nudge_after_boot_initializes_missing_remote_flag_and_stale_direction():
    async with gateway() as (client, state, _, _):
        state.pop("129")
        state["127"] = "forward_ok"
        result = await client.jog("backward", duration=0.1)
        assert result["127"] == "stop" and result["129"] is True
        assert result["123"] == "paused"


@pytest.mark.asyncio
async def test_remote_drive_holds_until_stop_and_enters_remote_mode():
    async with gateway() as (client, state, _, _):
        result = await client.remote_drive("forward")
        assert result["127"] == "forward_ok" and result["129"] is False
        result = await client.remote_drive("backward")
        assert result["127"] == "backward_ok"
        result = await client.remote_drive("stop")
        assert result["127"] == "stop" and result["129"] is False
        result = await client.remote_exit()
        assert result["129"] is True and state["123"] == "paused"


@pytest.mark.asyncio
async def test_remote_turn_always_transmits_latched_value_and_releases():
    async with gateway() as (client, state, seen, _):
        state["129"] = False
        sent = seen.count(13)
        result = await client.remote_turn("right")
        assert result["130"] == "right_ok" and seen.count(13) == sent + 1
        result = await client.remote_turn("stop")
        assert result["130"] == "stop"


@pytest.mark.asyncio
async def test_unconfirmed_drive_attempts_stop():
    async with gateway() as (client, state, _, _):
        state["129"] = False
        state["127"] = "stop"
        original = client._set_dp

        async def refuse_forward(dp, value, **kw):
            if value == "forward_ok":
                raise CommandNotConfirmed("test")
            return await original(dp, value, **kw)

        client._set_dp = refuse_forward
        with pytest.raises(CommandNotConfirmed):
            await client.remote_drive("forward")
        assert state["127"] == "stop"
