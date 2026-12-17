"""Bounded passive UDP discovery using the public Tuya format, not APK-derived keys.

Discovery is an unauthenticated hint; authenticate status before trusting it.
Background: https://github.com/jasonacox/tinytuya/blob/master/PROTOCOL.md
"""

import argparse
import hashlib
import json
import select
import socket
import struct
import time

from .common import ROOT, Recorder, lan, load_config

# Documented public discovery constant, not the owner's localKey.
UDP_KEY = hashlib.md5(b"yGAdlopoPVldABfn").digest()


def decode_datagram(raw):
    candidates = [raw]
    if raw.startswith(struct.pack(">I", 0x55AA)):
        candidates.extend((raw[16:-8], raw[20:-8]))
    for candidate in tuple(candidates):
        if candidate and len(candidate) % 16 == 0:
            try:
                candidates.append(lan._aes(UDP_KEY, candidate, decrypt=True))
            except ValueError:
                pass
    for candidate in candidates:
        try:
            result = json.loads(candidate[candidate.index(b"{") :].rstrip(b"\0"))
        except (ValueError, UnicodeError):
            continue
        if isinstance(result, dict) and "version" in result and "gwId" in result:
            return result
    return None


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", default=ROOT / "private/device.json")
    p.add_argument("--seconds", type=float, default=30)
    p.add_argument(
        "--output", help="Private discovery summaries; no address or ID values"
    )
    args = p.parse_args()
    if not 0 < args.seconds <= 300:
        p.error("Use 0 < seconds <= 300")
    config = load_config(args.config)
    if not config.get("device_id"):
        p.error("Private config needs device_id for discovery matching")
    recorder = Recorder(args.output)
    sockets = []
    seen = set()
    try:
        for port in (6666, 6667, 7000):
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            try:
                sock.bind(("", port))
                sockets.append(sock)
            except OSError:
                sock.close()
                recorder.record("port-unavailable", port=port)
        if not sockets:
            return 1
        end = time.monotonic() + args.seconds
        while (remaining := end - time.monotonic()) > 0:
            ready, _, _ = select.select(sockets, [], [], min(1, remaining))
            for sock in ready:
                raw, addr = sock.recvfrom(65535)
                result = decode_datagram(raw)
                if not result or result.get("gwId") != config["device_id"]:
                    continue
                summary = {
                    "reported_id_matches": True,
                    "protocol_version": str(result["version"]),
                    "port": sock.getsockname()[1],
                    "host_changed": addr[0] != config["host"],
                }
                signature = json.dumps(summary, sort_keys=True)
                if signature not in seen:
                    recorder.record("discovery", **summary)
                    seen.add(signature)
        recorder.record("complete", matching_summaries=len(seen))
        return 0
    finally:
        for sock in sockets:
            sock.close()


if __name__ == "__main__":
    raise SystemExit(main())
