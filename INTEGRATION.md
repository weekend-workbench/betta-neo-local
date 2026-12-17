# Betta Neo Local for Home Assistant

**OBSERVED** — The custom integration reads and controls the tested gateway using authenticated LAN protocol 3.4. It uses the gateway's per-device local key and makes no cloud-account requests. Sources: `custom_components/betta_neo/lan.py`; filtered live evidence listed in `SCHEMA.md`.

**UNKNOWN** — Operation with WAN access blocked, compatibility across other firmware/units, and long-term connection stability are not established.

## Entities

**OBSERVED** — Version 0.3.0 defines 19 entities. Names below are the suffixes under the device **Betta skimmer**; HA entity IDs can change if renamed. Sources: entity platform files and `tests/test_integration.py`.

| Entity name | HA type | DP | What it reports or changes |
| --- | --- | --- | --- |
| Battery remaining runtime | Sensor | 111 | Reported remaining hours; not battery percentage |
| Maximum battery runtime | Diagnostic sensor | 132 | Reported maximum hours |
| Pool temperature | Sensor | 112 | Schema Celsius value divided by 10; HA displays your configured temperature unit |
| Solar efficiency | Sensor | 116 | Reported percent; not watts |
| Operating state | Sensor | 123 | `running`, `paused`, or `stop` |
| Fault bitmap | Diagnostic sensor | 115 | Raw numeric bitmap; individual bits are UNKNOWN |
| Skimmer firmware | Diagnostic sensor | 102 | Reported skimmer version |
| Gateway firmware | Diagnostic sensor | 108 | Reported gateway version |
| Skimmer connection | Diagnostic binary sensor | 106 | Connected when the gateway's skimmer-offline flag is false |
| Charging | Binary sensor | 131 | Schema-declared charging boolean; charging source UNKNOWN |
| Operating mode | Select | 122 | Choose `continuous`, `schedule`, or `smart` |
| Start | Button | 123 | Request `running` |
| Pause | Button | 123 | Request `paused` |
| Stop | Button | 127, 129, 123 | Request remote Stop, exit remote mode, then autonomous Stop |
| Remote drive | Select | 127, 129 | `forward` / `backward` drive until `stop` or the drive time limit; also hosts the `betta_neo.turn` action |
| Drive time limit | Config number | — | Seconds before HA sends Stop to a forward/backward drive (default 15, 0 = no limit) |
| Schedule start | Time | 120 | First existing entry's start, whole minutes on the device clock |
| Schedule end | Time | 120 | First existing entry's end, same-day supported subset |
| Schedule enabled | Switch | 120 | Enable/disable the first existing entry |

**OBSERVED** — Gateway failure makes coordinator entities unavailable. When the gateway is reachable but DP106 reports the skimmer offline, skimmer entities are unavailable while gateway firmware and Skimmer connection can still report. Sensor entities are created only for their DPs present at setup. Buttons can show `unknown` before first use; their state records the last press rather than the skimmer's operating state. Sources: `entity.py`, `sensor.py`, `binary_sensor.py`, HA ButtonEntity code.

**OBSERVED** — Selecting Smart started operation in a live gateway readback. Mode changes can affect operation. Control confirmations are gateway state readbacks; independent physical-motion confirmation is **UNKNOWN**. Sources: `data/observations.json`; `SCHEMA.md`.

## Installation

1. Copy `custom_components/betta_neo` into HA's `custom_components` directory.
2. Restart that HA instance.
3. Add **Betta Neo Local** under Settings → Devices & services.
4. Enter the gateway address, device ID, and current per-device local key from your own paired unit.

**OBSERVED** — Configuration uses the device ID for stable HA identity and the local key for authentication. The integration has a key reauthentication form and a **Reconfigure** form for the gateway address and, optionally, a new local key (0.3.1). Re-pairing the gateway (for example reconnecting its Wi-Fi in AP mode) issues a new key; the old key then gets a session reset at the first handshake frame (observed 2026-12-02). To recover, see [docs/KEY-RECOVERY.md](docs/KEY-RECOVERY.md). Diagnostics omit credentials and identification/location DPs. Sources: `config_flow.py`, `diagnostics.py`, `entity.py`.

**OBSERVED** — The implementation uses HA Core's installed `cryptography` dependency. Development dependencies live in the project venv. Source: `manifest.json`, validation environment.

## How it communicates

**OBSERVED** — HA shares one authenticated TCP connection, polls every 30 seconds, sends heartbeats every eight seconds, and reconnects after a connection failure. Controls check the offline flag and require matching readback. Unloading or stopping HA closes the connection. Sources: `lan.py`, `coordinator.py`, `__init__.py`.

## Remote control (0.3.0)

**OBSERVED** — Mirrors the app's Remote Control screen (`SCHEMA.md`): top/bottom stay engaged until Stop; left/right turn while held.

- **Remote drive** select: `forward`/`backward` enter remote mode (DP129=false) and write DP127; the state follows DP127. HA sends Stop after **Drive time limit** seconds. `stop` writes DP127=stop.
- **`betta_neo.turn`** action (target: the Remote drive select; `direction` left/right/stop, `resend` default true): the first call writes DP130 left_ok/right_ok. Repeat calls are keep-alives; with `resend` they re-send DP130. No call for 1.5 s, or `direction: stop`, releases the turn by writing DP130=stop.
- After 10 s with no drive and no turn, HA leaves remote mode (DP127=stop, DP129=true). The Stop button still stops everything at once.
- **Betta remote card** (`custom:betta-remote-card`, served by the integration, no resource entry needed): Forward/Backward toggle (press again = Stop), Left/Right send `turn` on press, every `repeat_ms` (default 300) while held, and `stop` on release, pointer cancel, or tab hidden. Options: `entity`, `name`, `repeat_ms` (0 = single send), `resend`.

**OBSERVED** — The card's Forward/Backward/Stop and hold-to-turn worked on the tested unit with the defaults.

**UNKNOWN** — Whether one DP130 write turns the skimmer a fixed step or until DP130=stop, whether the app re-sends while held, whether writing DP130=stop is what the app does on release, and whether the firmware has its own drive timeout. The card's `repeat_ms`/`resend` options exist to test these. DP127/DP130 can retain values after a gateway restart, so Remote drive can read `forward` without motion. A network failure can prevent Stop delivery; the HA time limit and turn watchdog cannot help if the gateway is unreachable.

**OBSERVED** — `tools.gateway jog` keeps the bounded 0.5 s nudge for CLI diagnostics. Source: `lan.py:BettaGateway.jog`.

## Schedules and remaining protocol work

**OBSERVED** — The tested timer string encodes a count byte followed by five bytes per entry: big-endian start minutes, big-endian end minutes, and an enabled byte. Phone end-time edits, disable, and add were captured as DP120 changes; deletion was confirmed by the later post-restart snapshot, not by a captured deletion transition. Local edits/restoration were read back. Sources: `SCHEMA.md`, `schedule.py`.

**OBSERVED** — HA edits only the first existing entry, preserves additional entries, rejects invalid or overnight windows, and checks for a changed timer before writing. Times use the device's local clock at whole-minute precision. An empty or unparseable timer makes those controls unavailable. Sources: `schedule.py`, `lan.py:BettaGateway.update_first_schedule`, `time.py`, `switch.py`.

**OBSERVED** — Editing a schedule changes DP120 only; Operating mode is a separate control at DP122. This integration does not automatically select Schedule mode when editing an entry. Source: `lan.py:BettaGateway.update_first_schedule`.

**UNKNOWN** — Weekday semantics, overnight support, the firmware's maximum entry count, timezone/DST behavior, timer-group API usage, and cloud-independent execution have not been established. HA does not create/delete device schedule entries. HA automations can separately call Start/Pause/Stop.

## Validation

**OBSERVED** — Automated tests exercise authentication, fragmented/tampered frames, persistent connection reuse/cleanup, control refusal and confirmation failures, cancellation cleanup, schedule parsing/preservation, config flows, entity units, availability, diagnostics, and action routing. Source: `tests/`.

```bash
make setup
make check
```

**OBSERVED** — Validated on Home Assistant 2026.9.4. See `SCHEMA.md` for the recorded test results and `docs/PROTOCOL.md` for evidence limits.

## Development project

This repository contains the integration source, exploration tools, captured metadata, and tests. Start with [README.md](README.md) and [docs/EXPLORATION.md](docs/EXPLORATION.md). Historical observations and known unknowns are recorded in `SCHEMA.md`.
