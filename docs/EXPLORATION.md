# Exploring or modifying the data model

Run from this project root. Commands below use the project venv created by `make setup` (`work/poc/.venv`); no RE workspace, APK, emulator, Frida, cloud login, or system dependency change is needed.

## Offline first

```bash
work/poc/.venv/bin/python -m tools.data schema --dp 113
work/poc/.venv/bin/python -m tools.data diff data/samples/before.jsonl data/samples/after.jsonl
work/poc/.venv/bin/python -m tools.data validate data/samples/after.jsonl
work/poc/.venv/bin/python -m tools.data timeline data/samples/after.jsonl --dp 113
```

The sample captures are synthetic. `data/schema.json` is observed metadata, while `data/observations.json` preserves selected actual scalar findings. Your own raw captures belong under the ignored `private/` directory. Schema validation checks declared types/ranges/enums; it does not prove firmware semantics. Missing DPs are reported separately and are not automatically errors.

## Read a unit or watch one control

Copy `data/device.example.json` to the git-ignored `private/device.json` and fill it from your own unit's details; keep permissions 0600. Do not put real addresses/keys/IDs in command arguments or tracked files.

```bash
work/poc/.venv/bin/python -m tools.gateway --output private/captures/baseline.jsonl status
work/poc/.venv/bin/python -m tools.gateway --output private/captures/phone-test.jsonl watch --seconds 300 --interval 5 --label smart-screen
```

**OBSERVED** — The watcher keeps one authenticated connection and records only changed non-identity DPs after its baseline; files are created mode 0600. It closes on completion/cancellation. Sources: `tools/gateway.py`, `tools/common.py`. Output still contains device settings/readings and belongs in `private/`. No raw frames, localKey, device ID, location/account DPs or account responses are logged.

**UNKNOWN** — Concurrent gateway-client limits are unresolved. Coordinate LAN ownership: stop other direct probes and avoid running a second client alongside HA's persistent client. For HA-level investigation, temporarily disable Betta polling in HA if needed, then restore it. Disabling polling alone does not necessarily close a shared socket: explicitly unload/reload the Betta entry when transferring connection ownership. Do not stop unrelated HA integrations or the whole stack for ordinary capture.

Change only one official-app control per step; note its visible label and previous state. Compare changed DPs, then restore settings. An app opening or a mode change may itself alter DPs, so capture a fresh baseline first. Stop status is separate from physical motion. Do not infer whole bitmap/base64 structures from a single toggle. The current Smart-time, clock and update candidates are listed in SCHEMA.md.

## Deliberate local controls

Mutations require `--apply` and retain the client's existing allowlist/readback checks:

```bash
work/poc/.venv/bin/python -m tools.gateway --output private/captures/pause.jsonl set --dp 123 --value '"paused"' --apply
work/poc/.venv/bin/python -m tools.gateway --output private/captures/stop.jsonl stop --apply
work/poc/.venv/bin/python -m tools.gateway --output private/captures/nudge.jsonl jog forward --duration 0.5 --apply
work/poc/.venv/bin/python -m tools.gateway --output private/captures/timer.jsonl schedule --enabled false --apply
```

These operate the real device. Save the baseline and restore settings from that baseline, rather than a historical sample. The structured schedule command edits the first existing record only. Use dedicated `stop` for the full remote/autonomous Stop sequence; a raw DP123=stop write alone is narrower. Mode selection can start operation. A network error can prevent cleanup delivery; verify physical Stop separately.

No automatic “restore original timer” script is shipped: an old baseline can overwrite later legitimate settings. Use a fresh baseline, structured operations, and a controlled readback.

## Adding a field or operation

1. Locate the DP in `data/schema.json` and SCHEMA.md. Distinguish schema declaration, observed behavior, and an inferred meaning. Check historical captures with `tools.data` before requesting another live test.
2. Read-only sensor: add the entry to `sensor.py` with proven scale/unit and appropriate gateway/skimmer availability. Avoid inventing a duration/time-of-day meaning for DP113 or DP104. Preserve stable unique IDs.
3. New control: first obtain controlled evidence for the exact value/sequence. Review `lan.py:CONTROLS` and `_set_dp`; then add the narrow operation plus a real HA entity/service path. Do not enable arbitrary reset, pairing, identity or OTA writes just because the schema says rw.
4. Extend `tests/test_lan.py` with the independent fake gateway for protocol/failure/cleanup behavior; extend `tests/test_integration.py` for actual HA routing, units, availability and config-flow effects. Use synthetic data, not owner keys or captures.
5. Update the observed schema only when new evidence changes it. Preserve original declarations; put interpretations, confidence, and source references in SCHEMA.md or `data/observations.json`. Update the user guide and changelog for visible changes.
6. Run checks, then validate on a test Home Assistant instance only. Do not apply unverified changes to a production instance.

## Capture format

Baseline/snapshot: `{"kind":"baseline","time":"UTC ISO8601","dps":{"111":8}}`.

Changes: `{"kind":"changes","time":"UTC ISO8601","changes":{"111":{"before_present":true,"after_present":true,"before":8,"after":9}}}`.

`tools.data` reconstructs final state from these records and the copied legacy watch format. Presence flags distinguish a missing field from JSON null. Read-error events indicate observation gaps; a later diff does not establish when a physical change occurred within the gap. Never publish a full capture.

## Optional discovery diagnostic

```bash
work/poc/.venv/bin/python -m tools.discovery --seconds 30 --output private/captures/discovery.jsonl
```

This starts only a bounded foreground UDP listener on 6666/6667/7000 and closes it afterward; no broadcast or device command is sent. Only run it on a network you are authorized to monitor. No live discovery is run by the tests; decoder tests use synthetic datagrams.

**PUBLIC, NOT VERIFIED HERE** — The decoder reuses the public Tuya 55AA/plain/ECB discovery formats from the original investigation; it does not extract a UDP key from this binary. The discovery hint is unauthenticated and does not validate TCP credentials or skimmer connectivity. 6699/GCM discovery is not implemented here. A busy port or no matching packets does not establish that a gateway lacks LAN support. Source: tool code; public protocol reference in PROTOCOL.md.

Output gives only protocol version, port, matching-ID boolean and whether the configured address differs; it does not disclose the real ID or discovered address and does not rewrite configuration. Update `private/device.json` yourself when the gateway's address changes.
