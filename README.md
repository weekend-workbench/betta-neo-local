# Betta Neo Local

An **unofficial** Home Assistant integration that adds **local (LAN) control** to a Betta Neo Wi-Fi pool-skimmer gateway — a device that is normally cloud-only and has no official Home Assistant support.

This project reverses enough of the vendor's local LAN protocol to read the gateway's data points (DPs) and expose a small, tested subset as Home Assistant entities. Once configured, the integration talks directly to the gateway on your own network and makes no cloud-account requests.

> **Disclaimer — use at your own risk**
>
> - This is an **unofficial, reverse-engineered, proof-of-concept** project. It is **not affiliated with, endorsed by, or supported by** the device or app manufacturer.
> - It is provided **as-is, with no warranty of any kind**. The author takes **no responsibility** for anything that happens to your device, pool, network, Home Assistant setup, or data — including incorrect operation, damage, or a Stop command not being delivered.
> - The integration **physically actuates** the skimmer. Command confirmations are gateway state readbacks, not proof of physical motion, and a network failure can prevent Stop delivery.
> - The protocol was verified against a single tested gateway/firmware. Other units, firmware versions, or future app changes may not work.
> - You are responsible for obtaining and protecting your own gateway address, device ID, and local key. Never paste real keys or IDs into issues, logs, commits, or screenshots.

## What it does

- Connects to the gateway over TCP 6668 using the Tuya LAN 3.4 subset implemented in `custom_components/betta_neo/lan.py`.
- Authenticates with your unit's 16-character per-device **local key** and identifies it by **device ID**.
- Polls status every 30 seconds over one persistent connection, with 8-second heartbeats and reconnect on failure.
- Exposes 19 entities (sensors, binary sensors, selects, buttons, a schedule time/switch pair, and a config number) plus a bundled `betta-remote-card` for hold-to-turn remote control.
- Requires no cloud-account login at runtime.

See [INTEGRATION.md](INTEGRATION.md) for the full entity list, controls, schedules, and behavior.

## Requirements

- Home Assistant (tested on **2026.9.4**; see `data/migration.json`).
- A Betta Neo gateway already paired and reachable on your LAN (TCP 6668).
- Your own gateway **address**, **device ID**, and **16-character local key**.
- For development/tests only: Python 3.14. `make setup` creates the project venv at `work/poc/.venv`.

## Installation

### Manual (supported path)

1. Copy `custom_components/betta_neo` into your Home Assistant `config/custom_components/` directory.
2. Restart Home Assistant.
3. Go to **Settings → Devices & services → Add integration** and choose **Betta Neo Local**.
4. Enter the gateway address, device ID, and local key.

### HACS (custom repository)

1. In HACS, open the menu → **Custom repositories**.
2. Add `https://github.com/weekend-workbench/betta-neo-local` with category **Integration**.
3. Install **Betta Neo Local**, restart Home Assistant, then add it under **Settings → Devices & services**.

## Getting your device ID and local key

Because the device is cloud-only by design, the **device ID** and per-unit **local key** belong to your own paired gateway and are not shipped in this repo — this project cannot fetch them for you.

- Supply them yourself, for example from your own vendor account/app or however you extract them from a unit you own.
- The repo includes an optional example key-recovery workflow in [docs/KEY-RECOVERY.md](docs/KEY-RECOVERY.md) (`tools/key_recovery.py` plus Android-lab capture scripts). It is an advanced, bring-your-own-lab path — not a turnkey key extractor — and you can point an agent at that runbook to run it against a lab you set up.
- If you re-pair the gateway (for example reconnect it to Wi-Fi in AP mode), the local key changes. Use the integration's **Reconfigure** flow or `tools.key_recovery` to update it.
- Keep keys and device IDs out of issues, logs, commits, and screenshots.

## Repository layout

| Path | Contents |
| --- | --- |
| `custom_components/betta_neo/` | The Home Assistant integration (protocol, entities, config flow, remote card) |
| `data/` | Observed 35-DP schema, selected observations, synthetic sample captures, and a placeholder `device.example.json` |
| `docs/` | Protocol notes, exploration tools, and the optional key-recovery runbook |
| `tools/` | Offline schema/diff/validation, gateway CLI, discovery, packaging, key-recovery and lab capture helpers |
| `tests/` | Fake-gateway and HA integration tests using synthetic data |
| `SCHEMA.md` | Human-readable DP model with evidence/confidence labels |
| `INTEGRATION.md` | Entities, controls, schedules, and installation details |

## Development and tests

Requires Python 3.14. `make setup` creates the project venv; `make check` runs lint, format-check, and the test suite.

```bash
make setup
make check

work/poc/.venv/bin/python -m tools.data schema --dp 113
work/poc/.venv/bin/python -m tools.data diff data/samples/before.jsonl data/samples/after.jsonl
work/poc/.venv/bin/python -m tools.data validate data/samples/after.jsonl
```

Tests use an independent loopback fake gateway and synthetic captures; they do not contact a real device or external services. See [docs/EXPLORATION.md](docs/EXPLORATION.md) for the gateway CLI and how to add fields or operations safely.

## Privacy and credentials

- The integration stores the gateway address, device ID, and local key in Home Assistant's own config entry. Diagnostics omit credentials and identification/location DPs.
- The local `private/` directory is git-ignored and is where your own `device.json`, captures, and evidence belong. It is not part of this repository.
- `data/device.example.json` is a placeholder, `data/samples/` are synthetic, and tests use dummy keys.
- Never commit, paste, or attach real keys, device IDs, account details, or raw captures.

## Known limitations

- Verified only against the tested gateway/firmware; compatibility with other firmware or units is unknown.
- Physical motion is not independently confirmed. Readbacks reflect gateway state, and DP127/DP130 can retain stale values.
- WAN-independent operation, long-term connection stability, concurrent-client limits, fault-bit meanings, and advanced timer semantics (weekdays, overnight, timezone/DST) are unresolved or unsupported.
- Home Assistant edits only the first existing schedule entry and does not create or delete entries.
- Reset, pairing, identity, OTA, and ambiguous DP writes are intentionally not exposed.

See [SCHEMA.md](SCHEMA.md), [docs/PROTOCOL.md](docs/PROTOCOL.md), and the UNKNOWN notes in [INTEGRATION.md](INTEGRATION.md) for details.

## Documentation

- [INTEGRATION.md](INTEGRATION.md) — entities, controls, schedules, configuration
- [docs/EXPLORATION.md](docs/EXPLORATION.md) — offline tools, captures, adding fields
- [docs/PROTOCOL.md](docs/PROTOCOL.md) — verified LAN 3.4 subset and limits
- [docs/KEY-RECOVERY.md](docs/KEY-RECOVERY.md) — optional key-recovery example lab
- [SCHEMA.md](SCHEMA.md) — DP model with evidence labels
- [data/README.md](data/README.md) — data formats and provenance

## License

MIT — see [LICENSE](LICENSE).
