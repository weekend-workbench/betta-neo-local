"""Delegate HA operations to this HA repository's guarded dev-only wrapper."""

import importlib.util
import sys
from pathlib import Path


def load():
    # This dependency is the surrounding HA operations project, never the RE workspace.
    wrapper = Path(__file__).resolve().parents[2] / "ha-development/hadev.py"
    if not wrapper.is_file():
        raise SystemExit(
            "HA dev wrapper missing; local protocol/data tools remain usable"
        )
    spec = importlib.util.spec_from_file_location("betta_hadev", wrapper)
    dev = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(dev)
    return dev, dev.load()


def main():
    # Reuse the wrapper's command guard, including its out-of-band production blocks.
    wrapper = Path(__file__).resolve().parents[2] / "ha-development/hadev.py"
    if not wrapper.is_file():
        raise SystemExit("HA dev wrapper missing")
    import runpy

    sys.argv[0] = str(wrapper)
    runpy.run_path(str(wrapper), run_name="__main__")


if __name__ == "__main__":
    main()
