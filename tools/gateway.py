"""Reusable LAN capture and allowlisted control CLI. No cloud or raw-frame dumps."""

from __future__ import annotations

import argparse
import asyncio
import json
import sys

from .common import ROOT, Recorder, changes, filtered, lan, load_config


def parser():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--config", default=ROOT / "private/device.json")
    p.add_argument("--output", help="Append private filtered JSONL capture")
    p.add_argument("--quiet", action="store_true", help="Write capture without stdout")
    sub = p.add_subparsers(dest="action", required=True)
    sub.add_parser("status", help="Read current reported DPs")
    watch = sub.add_parser("watch", help="Hold one connection and record changed DPs")
    watch.add_argument("--seconds", type=float, default=300)
    watch.add_argument("--interval", type=float, default=5)
    watch.add_argument("--label", default="phone-control-watch")
    control = sub.add_parser("set", help="Write one client-allowlisted DP and confirm")
    control.add_argument("--dp", required=True)
    control.add_argument(
        "--value", required=True, help="JSON scalar, e.g. '\"paused\"'"
    )
    control.add_argument("--apply", action="store_true")
    jog = sub.add_parser(
        "jog", help="Direction, attempted Stop, remote-mode restoration"
    )
    jog.add_argument("direction", choices=tuple(lan.DIRECTIONS))
    jog.add_argument("--duration", type=float, default=0.5)
    jog.add_argument("--apply", action="store_true")
    timer = sub.add_parser(
        "schedule", help="Edit first existing timer, preserving others"
    )
    timer.add_argument("--start", help="HH:MM, device-local whole minutes")
    timer.add_argument("--end", help="HH:MM, same-day supported subset")
    timer.add_argument("--enabled", choices=("true", "false"))
    timer.add_argument("--apply", action="store_true")
    stop = sub.add_parser("stop", help="Remote Stop, exit remote mode, autonomous Stop")
    stop.add_argument("--apply", action="store_true")
    return p


def minute(text):
    hh, mm = (int(x) for x in text.split(":"))
    if not 0 <= hh < 24 or not 0 <= mm < 60:
        raise ValueError("Use HH:MM within one day")
    return hh * 60 + mm


async def run(args):
    if args.action not in ("status", "watch") and not args.apply:
        raise ValueError("A control requires --apply; no connection opened")
    if args.action == "watch" and (args.seconds <= 0 or args.interval < 1):
        raise ValueError("Watch needs positive seconds and interval >= 1 second")
    value = json.loads(args.value) if args.action == "set" else None
    updates = {}
    if args.action == "schedule":
        updates = {
            field: minute(getattr(args, field))
            for field in ("start", "end")
            if getattr(args, field) is not None
        }
        if args.enabled is not None:
            updates["enabled"] = args.enabled == "true"
        if not updates:
            raise ValueError("Supply at least one schedule field")
    config = load_config(args.config)
    client = lan.BettaGateway(
        config["host"],
        config["local_key"],
        port=config.get("port", 6668),
        persistent=True,
    )
    recorder = Recorder(args.output, quiet=args.quiet)
    try:
        before = await client.status()
        recorder.record("baseline", dps=filtered(before))
        if args.action == "watch":
            end = asyncio.get_running_loop().time() + args.seconds
            while (remaining := end - asyncio.get_running_loop().time()) > 0:
                await asyncio.sleep(min(args.interval, remaining))
                try:
                    after = await client.status()
                except lan.GatewayError as err:
                    recorder.record("read-error", error=type(err).__name__)
                    continue
                delta = changes(before, after)
                if delta:
                    recorder.record("changes", label=args.label, changes=delta)
                before = after
            recorder.record("watch-complete")
        elif args.action != "status":
            if args.action == "set":
                # Explicit Stop has the complete sequence; raw DP123 remains a narrow write.
                after = await client.set_dp(args.dp, value)
            elif args.action == "stop":
                after = await client.stop()
            elif args.action == "jog":
                after = await client.jog(args.direction, duration=args.duration)
            else:
                after = await client.update_first_schedule(**updates)
            recorder.record(
                "control-readback", action=args.action, changes=changes(before, after)
            )
            recorder.record("snapshot", dps=filtered(after))
    finally:
        await client.close()


def main():
    args = parser().parse_args()
    try:
        asyncio.run(run(args))
    except (lan.GatewayError, ValueError, OSError, KeyError):
        # Exception messages may contain a path, address, supplied JSON or credential.
        print(
            "Operation failed; check private configuration, arguments and gateway state.",
            file=sys.stderr,
        )
        return 1
    except KeyboardInterrupt:
        return 130
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
