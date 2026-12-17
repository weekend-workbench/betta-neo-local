# Betta gateway key recovery runbook

Use this when Home Assistant loses the Betta gateway. The usual case is after the gateway was reconnected to Wi-Fi with the BettaBot app (AP or EZ mode), reset, or re-paired. Re-pairing issues a **new local key**. The old key then stops working, even though the gateway is back on the network with all three LEDs green.

> **Optional / bring-your-own-lab path.** This runbook is an example workflow built around a rooted Android emulator lab (BettaBot logged in, Frida 16.6.6) reachable over SSH. The lab is not included and must be set up and configured by you. If you only need the integration, you do not need this tool — enter your device ID and local key directly through Home Assistant's **Reconfigure** form. If you want to run this workflow, point an agent at this file and your configured `private/key-recovery.json`; the steps below are self-contained.

One command checks everything, repairs the Android lab, captures the new key and updates Home Assistant:

```bash
work/poc/.venv/bin/python -m tools.key_recovery all
```

Exit code `0` means fixed and verified. `3` means a person must do the one thing the last `[...]` line says, then rerun the command. `1` means a failure; see [Troubleshooting](#troubleshooting).

## How it fits together

| Piece | Where | Role |
| --- | --- | --- |
| Betta gateway | LAN, TCP 6668, Tuya LAN protocol 3.4 | Authenticates every session with its 16-character local key. |
| `private/device.json` | this repo, git-ignored, mode 0600 | Host, port, device ID and local key used by the tools. |
| `private/key-recovery.json` | this repo, git-ignored, mode 0600 | Site settings for this tool (see [Site settings](#site-settings)). |
| HA integration `betta_neo` | `custom_components/betta_neo` in the HA config directory | Stores its own copy of host and key in its config entry. |
| android-lab (example) | Docker stack `android-lab` (container `android-lab-android-1`) on a lab host reachable over SSH | Rooted Android 14 emulator with the original BettaBot app, logged in to your BettaBot account. Frida 16.6.6 reads the key from the app's memory. |
| `tools/key_recovery.py` | this repo | The single script described here. |
| `tools/lab/lab-capture.sh`, `tools/lab/capture-device-keys.js` | copied into the lab's `/captures` on each run | The in-emulator capture. |

Host, lab, and deployment details are site-specific; put your own values in `private/key-recovery.json` (below).

## Site settings

The tool reads `private/key-recovery.json`. An environment variable with the upper-case name overrides a file value.

| Key | Meaning | Default |
| --- | --- | --- |
| `betta_lab_ssh` | SSH host (alias) of the lab host | `android-lab` |
| `betta_lab_vnc_url` | Lab screen (noVNC) URL, shown when a person must act | none |
| `komodo_dir` | Directory with the Komodo CLI `env` file, used to redeploy the lab stack | `~/komodo` |
| `ha_url` | Home Assistant base URL | `http://homeassistant.local:8123` |
| `ha_config_dir` | HA config directory mounted on the workstation (for the `core.config_entries` backup) | `/config` |
| `ha_backup_dir` | Where the pre-change `core.config_entries` backup is written (kept out of the HA config directory) | `private/backups/ha` |
| `betta_backup_dir` | Where `private/device.json` is backed up before it is rewritten | `private/backups` |

Example:

```json
{
  "betta_lab_ssh": "lab-host",
  "betta_lab_vnc_url": "http://lab-host:6081/vnc.html",
  "komodo_dir": "~/komodo",
  "ha_url": "http://homeassistant.local:8123",
  "ha_config_dir": "/mnt/ha/config",
  "ha_backup_dir": "~/backups/ha-config",
  "betta_backup_dir": "~/backups/betta-neo-local"
}
```

## Prerequisites

- Key-based SSH from the workstation to the lab host (the tool uses `BatchMode`).
- `HA_TOKEN` set in the environment (a long-lived HA token). Without it, the tool still recovers the key and stops before updating HA.
- The HA config directory mounted at `ha_config_dir`, read for the pre-change backup of `core.config_entries` (written to `ha_backup_dir`).
- Komodo CLI `km` and its `env` file in `komodo_dir` (only needed if the lab container is down).
- The project venv `work/poc/.venv` (`make setup` creates it).
- For first-time setup or a lost login only: the BettaBot account credentials and the lab's VNC password. Never paste either into chat or logs.

## What `all` does

1. **check** (read-only)
   - Tries a LAN 3.4 status read with the stored key.
     - `ok`: nothing to recover.
     - `auth`: the gateway accepted TCP, then reset the session or failed the key proof. The key changed.
     - Unreachable: the tool listens for the gateway's UDP broadcast to tell "moved to a new IP" from "offline".
   - Reads the HA config entry state.
   - Reads lab health: container state, restart count, Android boot, BettaBot installed, Frida server/client, disk free.
2. **doctor** (only if the key or host is wrong)
   - Deploys the `android-lab` stack through Komodo if it is not running, and waits up to 7 minutes for Android to boot.
   - Installs the original BettaBot APKs from `/inputs` if missing. It then exits with code 3, because a fresh install needs a person to log in.
   - Requires the Frida 16.6.6 client and at least 5 GiB free on the lab host.
3. **capture** (up to 3 attempts)
   - Copies the two lab files to `/captures` and starts the Frida server.
   - Launches BettaBot and freezes its `:monitor` anti-tamper process with `SIGSTOP` before it can kill the app (it kills the app about 25 s after launch while Frida runs).
   - Waits 15 s for the device list, then reads the already-loaded `DeviceBean` objects.
   - Writes them to `/opt/android-lab/captures/device-keys-<time>.json`, mode 0600, on the lab host.
   - Always cleans up: resumes the monitor, stops the Frida server it started, deletes the in-app copy and removes the port forward.
   - If the emulator restarts during an attempt, waits for boot and retries.
4. **apply**
   - Reads the newest capture over SSH into memory and selects the record whose `devId` equals the configured device ID. It never picks a record by position.
   - Proves the new key with a real LAN read, then backs up and rewrites `private/device.json`.
   - Backs up HA `core.config_entries`, then submits the integration's **Reconfigure** flow with host and key through HA's REST API.
   - Re-enables the entry if it was disabled, waits for `loaded` and confirms the Betta sensors report values.

The steps can be run one at a time: `check [--lab]`, `doctor`, `capture [--wait-user] [--attempts N] [--load-seconds N]`, `apply [--skip-ha]`. `all --force-capture` captures even when the stored key works.

## Manual path (if the script cannot be used)

1. Confirm the gateway is on the LAN: `ping <gateway IP>` and `nc -vz <gateway IP> 6668`. If TCP fails, find its IP in the router's client list.
2. Open the lab screen (`betta_lab_vnc_url`). Check that BettaBot shows the gateway on its home screen. Do not open the device details page; it crashes the app.
3. Run `work/poc/.venv/bin/python -m tools.key_recovery capture --wait-user`, then open BettaBot in the lab when asked.
4. Put the key into HA. Either run `tools.key_recovery apply`, or go to HA → Settings → Devices & services → Betta Neo Local → ⋮ → **Reconfigure** and enter the new local key. To read the key yourself, run in your own terminal (not in an agent chat): `ssh <lab host> 'cat /opt/android-lab/captures/device-keys-<time>.json'`.

## Troubleshooting

| Symptom (tool output) | Meaning and action |
| --- | --- |
| `[gateway] ... no broadcast heard` | Gateway has no power or no Wi-Fi. Check its 3 LEDs, power-cycle it and rerun. |
| `[gateway] gateway now broadcasts from <ip>` | DHCP moved it. `apply` updates the host along with the key; consider a DHCP reservation. |
| `[capture] emulator crashed/restarted` | Emulator segfault. See **Emulator GPU mode** below. The tool waits for boot and retries. |
| `RESULT error=app-died` or `no monitor process seen` | The app exited before the capture (the watchdog started late or the first launch after boot was slow). The tool retries automatically; a recorded run succeeded on attempt 2. |
| `RESULT error=no-devices-loaded` (exit 3) | BettaBot is not logged in or shows no devices. Log in via VNC with your account and region. **Never re-pair or reset the gateway from the lab.** |
| `RESULT error=frida-attach` | The first attach after a fresh launch can fail (`unable to write to process memory`); rerun. Frida must be 16.6.6 on both sides (17.x failed in testing). |
| `capture has N records, none uniquely matching` | The account shows other devices, or the gateway was replaced. Compare names/IDs privately before editing `private/device.json` by hand. |
| `HA runs an older betta_neo without the key field` | Deploy integration ≥ 0.3.1 to HA (see below) or use the UI Reconfigure form. |
| Play Store keeps crashing in logcat (`MANAGE_USERS or CREATE_USERS`) | Known and harmless for this task. It happened during a successful capture too. |

### Emulator GPU mode

With `-gpu software` (and `-gpu guest`, on emulator 37.2.12), the emulator can segfault in its host software renderer (Lavapipe/SwiftShader) whenever BettaBot draws its screens: 2 of 3 launches in testing. Using Mesa llvmpipe (`LIBGL_ALWAYS_SOFTWARE=1 GALLIUM_DRIVER=llvmpipe`, `-gpu host -feature -Vulkan`) avoided these restarts: three 60-second BettaBot launches and two real key captures ran with zero emulator restarts.

If crashes return, check `ssh <lab host> 'docker logs -t android-lab-android-1 | grep Segmentation'` and the container's `RestartCount`. Do not go back to `-gpu software` for a capture; it crashes reliably.

## Deploying an integration change to HA

The target config entry is the one your Home Assistant instance uses. For a component-only change:

1. Run `make check`.
2. Back up the live component: `cp -a <ha config>/custom_components/betta_neo <ha config>/backups/custom_components.betta_neo.bak.$(date +%Y%m%d_%H%M%S)`.
3. Copy only the changed component files into `<ha config>/custom_components/betta_neo/`.
4. Restart HA (HA refuses to restart on invalid config).
5. Record the change in the project's change log.

Roll back by copying the backup directory over the live one and restarting.

## Safety rules

- Keys and device IDs never go to chat, logs, commits or tickets. The tool prints neither. Capture files stay mode 0600 on the lab host.
- Never reset or re-pair the gateway from the lab, and never send skimmer commands from it.
- Do not log in to, log out of or clear data for BettaBot as a troubleshooting step. The logged-in profile is what makes capture possible.
- Every HA or private-config change is preceded by a backup.
