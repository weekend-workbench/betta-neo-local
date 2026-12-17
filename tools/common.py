"""Shared model and privacy helpers; import the protocol without bootstrapping HA."""

from __future__ import annotations

import importlib
import json
import os
import sys
import types
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_NAMESPACE = "betta_neo_protocol"
if _NAMESPACE not in sys.modules:
    package = types.ModuleType(_NAMESPACE)
    package.__path__ = [str(ROOT / "custom_components/betta_neo")]
    sys.modules[_NAMESPACE] = package
lan = importlib.import_module(f"{_NAMESPACE}.lan")
schedule = importlib.import_module(f"{_NAMESPACE}.schedule")


def model():
    return json.loads((ROOT / "data/schema.json").read_text())


def schema_by_id():
    return {str(dp["id"]): dp for dp in model()["schema"]}


def filtered(dps):
    return {
        str(k): v
        for k, v in dps.items()
        if str(k).isdigit() and str(k) not in lan.PRIVATE_DPS
    }


def changes(before, after):
    before, after = filtered(before), filtered(after)
    result = {}
    for dp in sorted(before.keys() | after.keys(), key=int):
        if (
            dp not in before
            or dp not in after
            or type(before[dp]) is not type(after[dp])
            or before[dp] != after[dp]
        ):
            result[dp] = {
                "before_present": dp in before,
                "after_present": dp in after,
                "before": before.get(dp),
                "after": after.get(dp),
            }
    return result


def load_config(path):
    config = json.loads(Path(path).read_text())
    if config.get("protocol") != "3.4":
        raise ValueError("Only the verified LAN 3.4 subset is supported")
    if not isinstance(config.get("host"), str) or not config["host"].strip():
        raise ValueError("A gateway host is required")
    return config


def timestamp():
    return datetime.now(UTC).isoformat()


class Recorder:
    """Append filtered records to a private file and optionally print them."""

    def __init__(self, path=None, *, quiet=False):
        self.path = Path(path) if path else None
        self.quiet = quiet
        if self.path:
            self.path.parent.mkdir(parents=True, exist_ok=True)

    def record(self, kind, **fields):
        event = {"kind": kind, "time": timestamp(), **fields}
        text = json.dumps(event, ensure_ascii=False, sort_keys=True)
        if self.path:
            fd = os.open(self.path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
            try:
                os.fchmod(fd, 0o600)
                with os.fdopen(fd, "a") as output:
                    output.write(text + "\n")
            except BaseException:
                # fdopen owns the fd once entered; avoid leaking on fchmod failure.
                try:
                    os.close(fd)
                except OSError:
                    pass
                raise
        if not self.quiet:
            print(text, flush=True)
        return event


def read_records(path):
    text = Path(path).read_text()
    try:
        value = json.loads(text)
    except ValueError:
        return [json.loads(line) for line in text.splitlines() if line.strip()]
    return value if isinstance(value, list) else [value]


def snapshot(path):
    """Reconstruct final state from snapshots and our/legacy change records."""
    current = None
    for record in read_records(path):
        kind = record.get("kind")
        if kind in ("changes", "change"):
            delta = record.get("changes", record.get("dps", {}))
        else:
            dps = record.get("dps")
            if isinstance(dps, dict):
                current = dict(dps)
            delta = record.get("changes", {})
        if current is None:
            continue
        for dp, values in delta.items():
            if not isinstance(values, dict) or "after" not in values:
                continue
            if values.get("after_present", True):
                current[dp] = values["after"]
            else:
                current.pop(dp, None)
    if current is None:
        raise ValueError("No baseline/snapshot found in capture")
    return filtered(current)
