"""Check, repair and re-key the Betta gateway connection end to end.

Subcommands:
  check    Read-only: gateway reachability/authentication, HA entry state, android-lab health.
  doctor   Repair the android-lab environment (deploy stack, wait for boot, install app/Frida).
  capture  Capture fresh device keys from the logged-in BettaBot app in android-lab.
  apply    Verify the newest captured key against the gateway, then update private config and HA.
  all      check -> doctor -> capture -> apply, stopping at the first step that needs a person.

Keys and device IDs are never printed. Captures stay mode 0600 on the lab host; this tool
reads them over SSH into memory only. See docs/KEY-RECOVERY.md.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shlex
import shutil
import socket
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path

from .common import ROOT, lan
from .discovery import decode_datagram

CONFIG = ROOT / "private/device.json"
# Site settings come from the git-ignored private/key-recovery.json; an environment
# variable of the same name (upper case) overrides a file value.
SITE_FILE = ROOT / "private/key-recovery.json"
_SITE = json.loads(SITE_FILE.read_text()) if SITE_FILE.exists() else {}


def site(name: str, default: str = "") -> str:
    return os.getenv(name.upper()) or _SITE.get(name) or default


LAB_SSH = site("betta_lab_ssh", "android-lab")
LAB_CONTAINER = "android-lab-android-1"
LAB_CAPTURES = "/opt/android-lab/captures"  # host side; /captures in the container
LAB_STACK = "android-lab"
KOMODO_DIR = Path(site("komodo_dir", str(Path.home() / "komodo"))).expanduser()
VNC_URL = site("betta_lab_vnc_url", "the lab's noVNC page")
HA_URL = site("ha_url", "http://homeassistant.local:8123")
HA_STORAGE = Path(site("ha_config_dir", "/config"))
HA_BACKUP_DIR = Path(
    site("ha_backup_dir", str(ROOT / "private/backups/ha"))
).expanduser()
BACKUP_DIR = Path(site("betta_backup_dir", str(ROOT / "private/backups"))).expanduser()
DOMAIN = "betta_neo"
LAB_FILES = ("lab-capture.sh", "capture-device-keys.js")

# Exit codes: 0 ok, 1 failure, 2 usage, 3 a person must act (see message).
NEEDS_PERSON = 3


def say(tag: str, msg: str) -> None:
    print(f"[{tag}] {msg}", flush=True)


def stamp() -> str:
    return datetime.now().strftime("%Y%m%d-%H%M%S")


def load_config() -> dict:
    return json.loads(CONFIG.read_text())


# ---------------------------------------------------------------- shell helpers


def run(cmd: list[str], timeout: float = 60, stdin: bytes | None = None):
    try:
        p = subprocess.run(
            cmd, check=False, input=stdin, capture_output=True, timeout=timeout
        )
    except subprocess.TimeoutExpired:
        return 124, "", "timeout"
    return (
        p.returncode,
        p.stdout.decode(errors="replace"),
        p.stderr.decode(errors="replace"),
    )


def ssh(command: str, timeout: float = 60, stdin: bytes | None = None):
    return run(
        ["ssh", "-o", "BatchMode=yes", "-o", "ConnectTimeout=8", LAB_SSH, command],
        timeout,
        stdin,
    )


def lab_exec(command: str, timeout: float = 60):
    return ssh(f"docker exec {LAB_CONTAINER} sh -c {shlex.quote(command)}", timeout)


def adb(command: str, timeout: float = 30):
    return lab_exec(f"adb -s emulator-5554 {command}", timeout)


# ---------------------------------------------------------------- gateway


async def _gateway_probe(host: str, port: int, key: str) -> str:
    try:
        await lan.BettaGateway(host, key, port=port, timeout=8).status()
        return "ok"
    except lan.AuthenticationError:
        return "auth"
    except lan.GatewayError as err:
        cause = err.__cause__
        if isinstance(cause, (ConnectionResetError, asyncio.IncompleteReadError)):
            # Observed 2026-12-02: after an AP-mode Wi-Fi re-pair the gateway accepts TCP
            # and then resets the session at the first frame encrypted with the old key.
            return "auth"
        return "unreachable"
    except ValueError:
        return "bad-key-format"


def gateway_status(host: str, port: int, key: str, tries: int = 3) -> str:
    result = "unreachable"
    for attempt in range(tries):
        result = asyncio.run(_gateway_probe(host, port, key))
        if result in ("ok", "bad-key-format"):
            return result
        if attempt + 1 < tries:
            time.sleep(5)
    return result


def tcp_open(host: str, port: int) -> bool:
    try:
        with socket.create_connection((host, port), timeout=3):
            return True
    except OSError:
        return False


def discover(device_id: str, seconds: float = 15) -> str | None:
    """Return the gateway's current IP from its UDP broadcast, if heard."""
    socks = []
    for port in (6666, 6667, 7000):
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.bind(("", port))
            s.settimeout(0.5)
            socks.append(s)
        except OSError:
            s.close()
    try:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            for s in socks:
                try:
                    raw, addr = s.recvfrom(65535)
                except OSError:
                    continue
                info = decode_datagram(raw)
                if info and info.get("gwId") == device_id:
                    return info.get("ip") or addr[0]
    finally:
        for s in socks:
            s.close()
    return None


# ---------------------------------------------------------------- Home Assistant


def ha_token() -> str | None:
    return os.getenv("HA_TOKEN")


async def _ha_ws(command: dict) -> object:
    import aiohttp

    async with (
        aiohttp.ClientSession() as session,
        session.ws_connect(HA_URL + "/api/websocket", timeout=30) as ws,
    ):
        await ws.receive_json()
        await ws.send_json({"type": "auth", "access_token": ha_token()})
        if (await ws.receive_json()).get("type") != "auth_ok":
            raise RuntimeError("HA authentication failed")
        await ws.send_json({"id": 1, **command})
        reply = await ws.receive_json()
    if not reply.get("success"):
        raise RuntimeError(f"HA {command['type']} failed: {reply.get('error')}")
    return reply.get("result")


def ha_ws(command: dict) -> object:
    return asyncio.run(_ha_ws(command))


def ha_rest(method: str, path: str, body: dict | None = None) -> dict:
    import requests

    r = requests.request(
        method,
        f"{HA_URL}{path}",
        headers={"Authorization": f"Bearer {ha_token()}"},
        json=body,
        timeout=60,
    )
    r.raise_for_status()
    return r.json()


def ha_entry() -> dict | None:
    entries = ha_ws({"type": "config_entries/get", "domain": DOMAIN}) or []
    return entries[0] if entries else None


def ha_sensor_states() -> dict[str, str]:
    states = ha_rest("GET", "/api/states")
    return {
        s["entity_id"]: s["state"]
        for s in states
        if s["entity_id"].startswith("sensor.betta_skimmer_")
    }


# ---------------------------------------------------------------- android-lab


def lab_status() -> dict:
    st: dict = {}
    code, out, _ = ssh(
        f"docker inspect -f '{{{{.State.Status}}}} {{{{.RestartCount}}}}' {LAB_CONTAINER}"
        " 2>/dev/null; df -BG --output=avail / | tail -1"
    )
    if code == 255:
        st["ssh"] = False
        return st
    st["ssh"] = True
    lines = out.split()
    if len(lines) >= 3:
        st["container"], st["restarts"] = lines[0], int(lines[1])
        st["free_gb"] = int(lines[2].rstrip("G"))
    else:
        st["container"] = "missing"
        st["free_gb"] = int(lines[-1].rstrip("G")) if lines else None
        return st
    if st["container"] != "running":
        return st
    _, out, _ = adb("shell getprop sys.boot_completed")
    st["booted"] = out.strip() == "1"
    if st["booted"]:
        _, out, _ = adb("shell pm path bettabot.com.cn")
        st["app_installed"] = "package:" in out
        code, _, _ = adb("shell test -x /data/local/tmp/frida-server16")
        st["frida_server"] = code == 0
        _, out, _ = lab_exec("/opt/frida/bin/frida --version")
        st["frida_client"] = out.strip()
    return st


def km_deploy() -> bool:
    say("doctor", f"deploying stack {LAB_STACK} through Komodo")
    cmd = (
        f"cd {shlex.quote(str(KOMODO_DIR))} && source ./env >/dev/null"
        f" && printf '\\n' | km execute deploy-stack {LAB_STACK}"
    )
    code, out, err = run(["bash", "-lc", cmd], timeout=600)
    if code != 0:
        say("doctor", f"Komodo deploy failed: {(err or out).strip()[-300:]}")
    return code == 0


def wait_boot(timeout: float = 420) -> bool:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        st = lab_status()
        if st.get("container") == "running" and st.get("booted"):
            return True
        time.sleep(10)
    return False


# ---------------------------------------------------------------- subcommands


def cmd_check(args) -> int:
    cfg = load_config()
    host, port = cfg["host"], int(cfg.get("port", 6668))
    problems = []

    say("gateway", f"configured host {host}:{port}")
    if tcp_open(host, port):
        result = gateway_status(host, port, cfg["local_key"])
        say("gateway", f"LAN 3.4 read with stored key: {result}")
        if result != "ok":
            problems.append("gateway-key" if result == "auth" else "gateway-read")
    else:
        say("gateway", "TCP 6668 not reachable; listening for its UDP broadcast")
        ip = discover(cfg["device_id"])
        if ip and ip != host:
            say("gateway", f"gateway now broadcasts from {ip} (host changed)")
            problems.append("gateway-host")
        elif ip:
            say("gateway", "broadcast heard from the configured host, TCP closed")
            problems.append("gateway-read")
        else:
            say("gateway", "no broadcast heard: check power and Wi-Fi (LEDs)")
            problems.append("gateway-offline")

    if ha_token():
        try:
            entry = ha_entry()
            if entry:
                say(
                    "ha",
                    f"entry state={entry['state']} disabled_by={entry.get('disabled_by')}",
                )
                if entry["state"] != "loaded" or entry.get("disabled_by"):
                    problems.append("ha-entry")
            else:
                say("ha", "no betta_neo config entry")
                problems.append("ha-missing")
        except Exception as err:  # noqa: BLE001 - report and continue the check
            say("ha", f"could not query HA: {err}")
            problems.append("ha-unreachable")
    else:
        say("ha", "HA_TOKEN not set; skipped")

    if args.lab or problems:
        st = lab_status()
        say("lab", json.dumps(st, sort_keys=True))
        if not st.get("ssh"):
            problems.append("lab-ssh")
        elif st.get("container") != "running" or not st.get("booted"):
            problems.append("lab-down")
        elif not st.get("app_installed") or not st.get("frida_server"):
            problems.append("lab-incomplete")
        if st.get("free_gb") is not None and st["free_gb"] < 5:
            problems.append("lab-disk")

    say("check", "OK" if not problems else "problems: " + ", ".join(problems))
    args.problems = problems
    return 0 if not problems else 1


def cmd_doctor(args) -> int:
    st = lab_status()
    if not st.get("ssh"):
        say("doctor", f"cannot SSH to {LAB_SSH}; fix SSH/host first")
        return 1
    if st.get("free_gb") is not None and st["free_gb"] < 5:
        say("doctor", f"lab host has {st['free_gb']} GiB free (<5); free space first")
        return 1
    if st.get("container") != "running" and not km_deploy():
        return 1
    if not wait_boot():
        say("doctor", "emulator did not finish booting within 7 min")
        return 1
    st = lab_status()
    if not st.get("app_installed"):
        say("doctor", "installing the original BettaBot APKs")
        code, out, _ = adb(
            "install-multiple /inputs/bettabot.com.cn.apk /inputs/config.arm64_v8a.apk",
            timeout=300,
        )
        if code != 0:
            say("doctor", f"install failed: {out.strip()[-200:]}")
            return 1
        say("doctor", f"BettaBot installed; log in via {VNC_URL}")
        return NEEDS_PERSON
    if not st.get("frida_server"):
        say("doctor", "frida-server16 missing; lab-capture.sh pushes it from /inputs")
    if st.get("frida_client") != "16.6.6":
        say(
            "doctor",
            f"unexpected Frida client {st.get('frida_client')!r} (need 16.6.6)",
        )
        return 1
    say("doctor", "lab ready")
    return 0


def push_lab_files() -> bool:
    for name in LAB_FILES:
        data = (ROOT / "tools/lab" / name).read_bytes()
        code, _, err = ssh(
            f"umask 077; cat > {LAB_CAPTURES}/{name}", stdin=data, timeout=30
        )
        if code != 0:
            say("capture", f"copy {name} failed: {err.strip()}")
            return False
    return True


def cmd_capture(args) -> int:
    if not push_lab_files():
        return 1
    mode = "wait" if args.wait_user else "launch"
    for attempt in range(1, args.attempts + 1):
        before = lab_status().get("restarts")
        say("capture", f"attempt {attempt}/{args.attempts} ({mode})")
        if mode == "wait":
            say("capture", f"open BettaBot now in {VNC_URL}")
        _, out, _ = lab_exec(
            f"sh /captures/lab-capture.sh {mode} {args.load_seconds}", timeout=720
        )
        for line in out.splitlines():
            if line.startswith(("STATUS", "FRIDA", "RESULT")):
                say("lab", line)
        if "RESULT ok" in out:
            return 0
        if "no-devices-loaded" in out:
            say(
                "capture",
                f"app shows no devices: log in to BettaBot in {VNC_URL}, then rerun",
            )
            return NEEDS_PERSON
        after = lab_status()
        if after.get("restarts") != before:
            say("capture", "emulator crashed/restarted (known GPU segfault); waiting")
            if not wait_boot():
                return 1
        time.sleep(5)
    say("capture", "all attempts failed; see docs/KEY-RECOVERY.md troubleshooting")
    return 1


def newest_capture() -> list[dict] | None:
    code, out, _ = ssh(
        f"ls -1t {LAB_CAPTURES}/device-keys-*.json 2>/dev/null | head -1"
    )
    path = out.strip()
    if not path:
        return None
    code, out, _ = ssh(f"cat {shlex.quote(path)}")
    if code != 0:
        return None
    say("apply", f"using capture {Path(path).name}")
    return json.loads(out)


def backup_private_config() -> None:
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dst = BACKUP_DIR / f"device.json.bak-{stamp()}-rekey"
    shutil.copy2(CONFIG, dst)
    os.chmod(dst, 0o600)
    say("apply", f"backed up private/device.json to {dst}")


def backup_ha_entries() -> None:
    src = HA_STORAGE / ".storage/core.config_entries"
    if HA_BACKUP_DIR.is_relative_to("/mnt/data") and not os.path.ismount("/mnt/data"):
        raise SystemExit(
            "NAS /mnt/data is not mounted; refusing to change HA without a backup"
        )
    HA_BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    dst = HA_BACKUP_DIR / f"core.config_entries.bak.{stamp()}"
    shutil.copy2(src, dst)
    say("apply", f"backed up HA {src.name} to {dst}")


def ha_apply(host: str, key: str) -> int:
    entry = ha_entry()
    if not entry:
        say("apply", "no betta_neo entry in HA; add the integration in the UI")
        return NEEDS_PERSON
    backup_ha_entries()
    form = ha_rest(
        "POST",
        "/api/config/config_entries/flow",
        {"handler": DOMAIN, "entry_id": entry["entry_id"]},
    )
    fields = {f.get("name") for f in form.get("data_schema", [])}
    if form.get("step_id") != "reconfigure" or "local_key" not in fields:
        if form.get("flow_id"):
            ha_rest("DELETE", f"/api/config/config_entries/flow/{form['flow_id']}")
        say(
            "apply",
            "HA runs an older betta_neo without the key field in Reconfigure;"
            " deploy >= 0.3.1 or use the integration's Reconfigure/Re-authenticate UI",
        )
        return NEEDS_PERSON
    result = ha_rest(
        "POST",
        f"/api/config/config_entries/flow/{form['flow_id']}",
        {"host": host, "local_key": key},
    )
    if result.get("reason") != "reconfigure_successful":
        say("apply", f"HA rejected the update: {result.get('errors') or result}")
        return 1
    say("apply", "HA entry updated with the new key")
    if entry.get("disabled_by"):
        ha_ws(
            {
                "type": "config_entries/disable",
                "entry_id": entry["entry_id"],
                "disabled_by": None,
            }
        )
        say("apply", "re-enabled the HA entry")
    for _ in range(18):
        time.sleep(5)
        entry = ha_entry()
        if entry and entry["state"] == "loaded":
            break
    states = ha_sensor_states()
    bad = sorted(k for k, v in states.items() if v in ("unavailable", "unknown"))
    say("apply", f"HA entry state={entry and entry['state']}; sensors={len(states)}")
    if entry and entry["state"] == "loaded" and len(bad) < len(states):
        say("apply", "HA verified: entry loaded, sensors reporting")
        return 0
    say("apply", f"HA not healthy yet; unavailable: {', '.join(bad) or 'none'}")
    return 1


def cmd_apply(args) -> int:
    cfg = load_config()
    records = newest_capture()
    if not records:
        say("apply", "no capture found; run capture first")
        return 1
    match = [r for r in records if r.get("devId") == cfg["device_id"]]
    if len(match) != 1 or not match[0].get("localKey"):
        say(
            "apply",
            f"capture has {len(records)} records, none uniquely matching the configured"
            " gateway device ID; stop (do not pick a record by position)",
        )
        return 1
    key = match[0]["localKey"]
    host = cfg["host"]
    if not tcp_open(host, int(cfg.get("port", 6668))):
        ip = discover(cfg["device_id"])
        if not ip:
            say("apply", "gateway not reachable and not broadcasting")
            return 1
        say("apply", f"gateway moved to {ip}")
        host = ip
    result = gateway_status(host, int(cfg.get("port", 6668)), key)
    say("apply", f"LAN 3.4 read with the captured key: {result}")
    if result != "ok":
        return 1
    if key != cfg["local_key"] or host != cfg["host"]:
        backup_private_config()
        cfg.update(local_key=key, host=host)
        tmp = CONFIG.with_suffix(".tmp")
        tmp.write_text(json.dumps(cfg, indent=2) + "\n")
        os.chmod(tmp, 0o600)
        tmp.replace(CONFIG)
        say("apply", "private/device.json updated")
    else:
        say("apply", "private/device.json already has this key")
    if args.skip_ha:
        return 0
    if not ha_token():
        say(
            "apply",
            "HA_TOKEN not set; update HA via the integration's Reconfigure form",
        )
        return NEEDS_PERSON
    return ha_apply(host, key)


def cmd_all(args) -> int:
    args.lab = True
    if cmd_check(args) == 0 and not args.force_capture:
        say("all", "nothing to fix")
        return 0
    problems = set(args.problems)
    if problems & {"gateway-offline"}:
        say("all", "gateway offline: power-cycle it / check its Wi-Fi LEDs, then rerun")
        return NEEDS_PERSON
    if problems & {"gateway-key", "gateway-host", "gateway-read"} or args.force_capture:
        for step in (cmd_doctor, cmd_capture, cmd_apply):
            code = step(args)
            if code != 0:
                return code
        return 0
    if problems & {"ha-entry"}:
        say("all", "gateway is fine; HA entry not loaded -> running apply to resync HA")
        return cmd_apply(args)
    say("all", "remaining problems need manual review: " + ", ".join(sorted(problems)))
    return 1


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = p.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="read-only diagnosis")
    c.add_argument("--lab", action="store_true", help="also check android-lab")
    sub.add_parser("doctor", help="repair android-lab")
    for name in ("capture", "all"):
        s = sub.add_parser(name)
        s.add_argument(
            "--wait-user",
            action="store_true",
            help="wait for a person to open BettaBot instead of launching it",
        )
        s.add_argument("--attempts", type=int, default=3)
        s.add_argument("--load-seconds", type=int, default=15)
        s.add_argument("--skip-ha", action="store_true")
        if name == "all":
            s.add_argument(
                "--force-capture",
                action="store_true",
                help="capture even when the stored key still works",
            )
    a = sub.add_parser("apply", help="apply the newest capture")
    a.add_argument("--skip-ha", action="store_true")
    args = p.parse_args(argv)
    handler = {
        "check": cmd_check,
        "doctor": cmd_doctor,
        "capture": cmd_capture,
        "apply": cmd_apply,
        "all": cmd_all,
    }[args.cmd]
    return handler(args)


if __name__ == "__main__":
    sys.exit(main())
