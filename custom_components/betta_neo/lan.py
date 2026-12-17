"""Independent asyncio client for the verified Betta gateway LAN 3.4 subset.

No cloud account, discovery listener, or device identity payload is required.
HA reuses one authenticated connection with heartbeats. One-shot diagnostics
can use short connections. The gateway's concurrent-client limits are unknown.
"""

from __future__ import annotations

import asyncio
import hmac
import json
import os
import struct
import time
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress
from dataclasses import replace

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .schedule import decode_schedules, encode_schedules

PREFIX = 0x55AA
FOOTER = 0xAA55
VERSION_HEADER = b"3.4" + bytes(12)
MAX_FRAME = 1024 * 1024
# Daily controls only. Pairing/reset/identity/OTA and undecoded fields are excluded.
CONTROLS = {
    "122": ("continuous", "schedule", "smart"),
    "123": ("running", "paused", "stop"),
    "126": (False, True),
    "127": ("forward_ok", "backward_ok", "stop"),
    "129": (False, True),
    "130": ("left_ok", "right_ok", "stop"),
}
DRIVE = {"forward": "forward_ok", "backward": "backward_ok", "stop": "stop"}
TURN = {"left": "left_ok", "right": "right_ok", "stop": "stop"}
DIRECTIONS = {
    "forward": ("127", "forward_ok"),
    "backward": ("127", "backward_ok"),
    "left": ("130", "left_ok"),
    "right": ("130", "right_ok"),
}
PRIVATE_DPS = {"101", "105", "107", "109", "110", "114"}


class GatewayError(Exception):
    """The gateway could not complete an authenticated operation."""


class AuthenticationError(GatewayError):
    """Frame integrity or the session nonce proof failed."""


class ProtocolError(GatewayError):
    """An authenticated frame could not be interpreted."""


class CommandNotConfirmed(GatewayError):
    """A sent control was not confirmed by a subsequent status read."""


def _aes(key: bytes, data: bytes, *, decrypt: bool = False, pad: bool = True) -> bytes:
    if not decrypt and pad:
        padder = padding.PKCS7(128).padder()
        data = padder.update(data) + padder.finalize()
    cipher = Cipher(algorithms.AES(key), modes.ECB())
    operation = cipher.decryptor() if decrypt else cipher.encryptor()
    data = operation.update(data) + operation.finalize()
    if decrypt and pad:
        unpadder = padding.PKCS7(128).unpadder()
        data = unpadder.update(data) + unpadder.finalize()
    return data


def encode_frame(sequence: int, command: int, payload: bytes, key: bytes) -> bytes:
    if command == 13:
        payload = VERSION_HEADER + payload
    encrypted = _aes(key, payload)
    raw = struct.pack(">4I", PREFIX, sequence, command, len(encrypted) + 36) + encrypted
    return raw + hmac.digest(key, raw, "sha256") + struct.pack(">I", FOOTER)


def decode_frame(raw: bytes, key: bytes) -> tuple[int, bytes]:
    if len(raw) < 56:
        raise ProtocolError("Truncated gateway frame")
    prefix, _, command, length = struct.unpack(">4I", raw[:16])
    if prefix != PREFIX or length != len(raw) - 16 or length > MAX_FRAME:
        raise ProtocolError("Invalid gateway frame length or prefix")
    if raw[-4:] != struct.pack(">I", FOOTER):
        raise ProtocolError("Invalid gateway frame footer")
    if not hmac.compare_digest(hmac.digest(key, raw[:-36], "sha256"), raw[-36:-4]):
        raise AuthenticationError("Gateway frame authentication failed")
    if struct.unpack(">I", raw[16:20])[0] != 0:
        raise ProtocolError("Gateway returned a nonzero result code")
    payload = raw[20:-36]
    try:
        payload = _aes(key, payload, decrypt=True) if payload else b""
    except ValueError as err:
        raise ProtocolError("Invalid encrypted gateway payload") from err
    if payload.startswith(b"3.4"):
        payload = payload[15:]
    return command, payload


def parse_dps(payload: bytes) -> dict[str, object] | None:
    if not payload:
        return None
    try:
        value = json.loads(payload)
    except (ValueError, UnicodeError) as err:
        raise ProtocolError("Gateway returned a non-JSON status") from err
    if not isinstance(value, dict):
        raise ProtocolError("Gateway status is not an object")
    data = value.get("data", value)
    if not isinstance(data, dict) or "dps" not in data:
        return None
    dps = data["dps"]
    if not isinstance(dps, dict):
        raise ProtocolError("Gateway data points are not an object")
    return {str(k): v for k, v in dps.items() if str(k).isdigit()}


def _same_value(dp: str, actual: object, wanted: object) -> bool:
    if dp == "120":
        try:
            return decode_schedules(actual) == decode_schedules(wanted)
        except ValueError:
            return False
    return type(actual) is type(wanted) and actual == wanted


class _Session:
    def __init__(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter, key: bytes
    ):
        self.reader = reader
        self.writer = writer
        self.key = key
        self.sequence = 0

    async def send(self, command: int, payload: bytes) -> None:
        self.sequence += 1
        self.writer.write(encode_frame(self.sequence, command, payload, self.key))
        await self.writer.drain()

    async def receive(self) -> tuple[int, bytes]:
        header = await self.reader.readexactly(16)
        prefix, _, _, length = struct.unpack(">4I", header)
        if prefix != PREFIX or not 40 <= length <= MAX_FRAME:
            raise ProtocolError("Invalid gateway frame header")
        return decode_frame(header + await self.reader.readexactly(length), self.key)

    async def authenticate(self) -> None:
        nonce = os.urandom(16)
        await self.send(3, nonce)
        command, reply = await self.receive()
        if command != 4 or len(reply) != 48:
            raise ProtocolError("Unexpected session negotiation response")
        if not hmac.compare_digest(reply[16:], hmac.digest(self.key, nonce, "sha256")):
            raise AuthenticationError("Gateway session nonce proof failed")
        remote = reply[:16]
        await self.send(5, hmac.digest(self.key, remote, "sha256"))
        self.key = _aes(
            self.key, bytes(a ^ b for a, b in zip(nonce, remote)), pad=False
        )

    async def status(self) -> dict[str, object]:
        await self.send(16, b"{}")
        while True:
            command, payload = await self.receive()
            if command == 16 and (dps := parse_dps(payload)) is not None:
                return dps


class BettaGateway:
    """A serialized, authenticated connection for each read/control transaction."""

    def __init__(
        self,
        host: str,
        local_key: str,
        *,
        port: int = 6668,
        timeout: float = 8,
        persistent: bool = False,
    ):
        try:
            self._key = local_key.encode("ascii")
        except UnicodeError as err:
            raise ValueError("The local key must contain 16 ASCII characters") from err
        if len(self._key) != 16:
            raise ValueError("The local key must contain 16 ASCII characters")
        self.host = host
        self.port = port
        self.timeout = timeout
        self._lock = asyncio.Lock()
        self._controls_lock = asyncio.Lock()
        self.persistent = persistent
        self._cached_session: _Session | None = None
        self._heartbeat_task: asyncio.Task | None = None

    async def _disconnect(self) -> None:
        session, self._cached_session = self._cached_session, None
        task, self._heartbeat_task = self._heartbeat_task, None
        if task is not None and task is not asyncio.current_task():
            task.cancel()
            try:
                await task
            except asyncio.CancelledError:
                pass
        if session is not None:
            session.writer.close()
            try:
                async with asyncio.timeout(1):
                    await session.writer.wait_closed()
            except (OSError, TimeoutError):
                pass

    async def close(self) -> None:
        async with self._lock:
            await self._disconnect()

    async def _heartbeat(self, session: _Session) -> None:
        try:
            while True:
                await asyncio.sleep(8)
                async with self._lock:
                    if self._cached_session is not session:
                        return
                    try:
                        async with asyncio.timeout(self.timeout):
                            await session.send(9, b"{}")
                    except (OSError, TimeoutError):
                        await self._disconnect()
                        return
        except asyncio.CancelledError:
            return

    @asynccontextmanager
    async def _session(self) -> AsyncIterator[_Session]:
        async with self._lock:
            try:
                async with asyncio.timeout(self.timeout):
                    session = self._cached_session
                    if session is None:
                        reader, writer = await asyncio.open_connection(
                            self.host, self.port
                        )
                        session = self._cached_session = _Session(
                            reader, writer, self._key
                        )
                        await session.authenticate()
                        if self.persistent:
                            self._heartbeat_task = asyncio.create_task(
                                self._heartbeat(session)
                            )
                    yield session
            except (OSError, TimeoutError, asyncio.IncompleteReadError) as err:
                await self._disconnect()
                raise GatewayError("Gateway connection failed or timed out") from err
            except (AuthenticationError, ProtocolError, asyncio.CancelledError):
                await self._disconnect()
                raise
            finally:
                if not self.persistent:
                    await self._disconnect()

    async def status(self) -> dict[str, object]:
        async with self._session() as session:
            return await session.status()

    async def set_dp(self, dp: str, value: object) -> dict[str, object]:
        async with self._controls_lock:
            return await self._set_dp(dp, value)

    async def _set_dp(
        self,
        dp: str,
        value: object,
        *,
        force: bool = False,
        expected_timer: str | None = None,
    ) -> dict[str, object]:
        allowed = CONTROLS.get(dp)
        if dp == "120":
            decode_schedules(value)
        elif allowed is None or not any(
            type(value) is type(v) and value == v for v in allowed
        ):
            raise ValueError("Unsupported control or control value")
        async with self._session() as session:
            before = await session.status()
            if before.get("106") is not False:
                raise GatewayError("Skimmer unavailable; no control sent")
            if expected_timer is not None and before.get("120") != expected_timer:
                raise GatewayError("Timer changed concurrently; refresh and retry")
            if not force and dp in before and _same_value(dp, before[dp], value):
                return before
            message = {
                "protocol": 5,
                "t": int(time.time()),
                "data": {"dps": {dp: value}},
            }
            await session.send(13, json.dumps(message, separators=(",", ":")).encode())
            # A gateway ACK is not confirmation from the skimmer. Read back the
            # value, allowing time for the gateway-to-skimmer link to report it.
            for attempt in range(4):
                if attempt:
                    await asyncio.sleep(0.5)
                status = await session.status()
                if (
                    status.get("106") is False
                    and dp in status
                    and _same_value(dp, status[dp], value)
                ):
                    return status
            raise CommandNotConfirmed("Control sent but its state was not confirmed")

    async def jog(self, direction: str, *, duration: float = 0.5) -> dict[str, object]:
        """A bounded direction command with Stop and remote-mode restoration.

        Turn reports may retain the last result. Always transmit a direction and
        Stop even when its cached value matches. Stop delivery is attempted on
        errors/cancellation; a gateway/network failure is reported to the caller.
        """
        if direction not in DIRECTIONS or not 0.1 <= duration <= 2:
            raise ValueError("Unsupported direction or nudge duration")
        async with self._controls_lock:
            before = await self.status()
            remote_exit = before.get("129")
            if before.get("106") is not False:
                raise GatewayError("Skimmer remote control is unavailable")
            restore_exit = remote_exit if isinstance(remote_exit, bool) else True
            try:
                await self._set_dp("127", "stop", force=True)
                if not isinstance(remote_exit, bool):
                    await self._set_dp("129", True)
                await self._set_dp("129", False)
                dp, value = DIRECTIONS[direction]
                await self._set_dp(dp, value, force=True)
                await asyncio.sleep(duration)
            finally:

                async def restore():
                    try:
                        await self._set_dp("127", "stop", force=True)
                    finally:
                        await self._set_dp("129", restore_exit)

                cleanup = asyncio.create_task(restore())
                try:
                    await asyncio.shield(cleanup)
                except asyncio.CancelledError:
                    await cleanup
                    raise
            return await self.status()

    async def _enter_remote(self) -> dict[str, object]:
        status = await self.status()
        if status.get("106") is not False:
            raise GatewayError("Skimmer remote control is unavailable")
        if status.get("129") is not False:
            if not isinstance(status.get("129"), bool):
                await self._set_dp("129", True)
            status = await self._set_dp("129", False)
        return status

    async def remote_drive(self, direction: str) -> dict[str, object]:
        """Drive forward/backward until a later Stop, like the app's top/bottom."""
        value = DRIVE[direction]
        async with self._controls_lock:
            if value == "stop":
                return await self._set_dp("127", "stop", force=True)
            status = await self._enter_remote()
            if status.get("127") != "stop":
                await self._set_dp("127", "stop", force=True)
            try:
                return await self._set_dp("127", value, force=True)
            except BaseException:
                with suppress(GatewayError):
                    await asyncio.shield(self._set_dp("127", "stop", force=True))
                raise

    async def remote_turn(self, direction: str) -> dict[str, object]:
        """Send one left/right turn request; DP130 latches, so always transmit."""
        value = TURN[direction]
        async with self._controls_lock:
            if value != "stop":
                await self._enter_remote()
            return await self._set_dp("130", value, force=True)

    async def remote_exit(self) -> dict[str, object]:
        """Leave remote mode after Stop so autonomous operation can resume."""
        async with self._controls_lock:
            await self._set_dp("127", "stop", force=True)
            return await self._set_dp("129", True)

    async def stop(self) -> dict[str, object]:
        """Stop both remote propulsion and normal autonomous operation."""
        async with self._controls_lock:
            await self._set_dp("127", "stop", force=True)
            await self._set_dp("129", True)
            return await self._set_dp("123", "stop")

    async def update_first_schedule(self, **changes) -> dict[str, object]:
        """Edit the first existing entry while preserving every other entry."""
        if not changes or set(changes) - {"start", "end", "enabled"}:
            raise ValueError("Unsupported schedule change")
        async with self._controls_lock:
            before = await self.status()
            try:
                schedules = decode_schedules(before.get("120"))
                if not schedules:
                    raise ValueError("No existing schedule entry")
                updated = (replace(schedules[0], **changes), *schedules[1:])
                value = encode_schedules(updated)
            except ValueError as err:
                raise GatewayError(str(err)) from err
            return await self._set_dp("120", value, expected_timer=before["120"])
