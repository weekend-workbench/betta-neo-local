# Verified integration protocol subset

**OBSERVED** — The tested gateway accepted authenticated LAN 3.4 reads and selected controls. The integration implements this subset directly in `custom_components/betta_neo/lan.py`; tests use an independently encoded fake gateway. Evidence: filtered owner-local live capture (not published) and `tests/test_lan.py`.

**PUBLIC, NOT VERIFIED HERE** — [TinyTuya PROTOCOL.md](https://github.com/jasonacox/tinytuya/blob/master/PROTOCOL.md) is the public background used during initial implementation. The live gateway verified the implemented 3.4 subset; the handshake math was not independently extracted in full from the APK. Do not turn this implementation into a claim about other revisions or firmware.

## Transport and frames

**OBSERVED** — TCP port 6668; no TLS or cloud request is used by this client. Multi-byte integers are big-endian. Source: `lan.py:encode_frame`, `decode_frame`, `_Session.authenticate`; prior successful live exchanges summarized above.

```text
Request:
  prefix u32 = 0x000055AA
  sequence u32
  command u32
  length u32 = ciphertext_length + 32 + 4
  ciphertext = AES-128-ECB(key, PKCS#7(plaintext))
  HMAC-SHA256(key, header || ciphertext), 32 bytes
  footer u32 = 0x0000AA55

Response:
  same header
  return_code u32 (0 in verified exchanges)
  ciphertext
  HMAC-SHA256(key, header || return_code || ciphertext)
  footer u32
```

**OBSERVED** — The response length covers the return code, ciphertext, HMAC, and footer. Response sequence values need not echo requests. The decoder verifies HMAC/footer/length and rejects nonzero results before using the payload. Source: `decode_frame`, original live protocol observation, independent frame tests.

## Session authentication

**OBSERVED** — `K` is your unit's per-device 16-byte ASCII local key. The working sequence is:

```text
client cmd 3: nonceA[16]
gateway cmd 4: nonceB[16] || HMAC-SHA256(K, nonceA)
client verifies the proof
client cmd 5: HMAC-SHA256(K, nonceB)
session_key = AES-128-ECB(K, nonceA XOR nonceB), no padding
```

**OBSERVED** — Handshake frames use K; later traffic uses the session key. The key is loaded from your private configuration and never embedded in source/tests. Source: `_Session.authenticate`, synthetic tests. The app's embedded credentials are not needed or copied into this project.

## Commands used by this integration

| Confidence | Command | Body / handling | Source |
| --- | --- | --- | --- |
| OBSERVED | 16, status | `{}`; response JSON includes `dps` | `_Session.status`, filtered live baselines |
| OBSERVED | 13, control | Encrypted plaintext begins with `b"3.4" + 12 zero bytes`, then the JSON below | `encode_frame`, `_set_dp`; confirmed live writes |
| OBSERVED | 9, heartbeat | `{}`; app-independent client sends every eight seconds | `_heartbeat`; recorded one-minute live connection test |

```json
{"protocol":5,"t":1234567890,"data":{"dps":{"123":"paused"}}}
```

The timestamp above is a synthetic example. **OBSERVED** — Real controls use integer Unix seconds. This tested gateway path does not require devId/cid in the control body; the device ID is used for HA identity. Source: `lan.py`, successful gateway control records. **UNKNOWN** — Routing for other gateway/subdevice models is not established.

**OBSERVED** — Status parsing accepts top-level `dps` or `data.dps`, stripping a 15-byte 3.4 header when present. The client waits for a command-16 response; it does not use a push subscription as HA's state source. Source: `parse_dps`, `_Session.status`.

## DP model and write boundary

**OBSERVED** — `data/schema.json` holds the 35 captured SDK schema entries, including original names, type/range/unit/scale and ro/rw declarations. This was a post-reload SDK snapshot, not a captured parsed cloud API response. Sources: owner-local post-reload SDK snapshot (not published), SCHEMA.md. The runtime protocol does not download this schema.

**OBSERVED** — Measurements use `raw / 10**scale`. DP111 and DP132 declare hours; DP116 percent; DP112 Celsius scale 1. Schema rw does not establish that a setting should be exposed or written. Source: schema and `sensor.py`.

**OBSERVED** — Client allowlist: DP122 modes, DP123 run state, DP126 temperature-unit flag, DP127 forward/backward/Stop, DP129 remote exit, DP130 left/right/stop (stop = turn release, added 0.3.0); DP120 accepts only strictly parsed schedule strings. Reset, pairing, identity, OTA and unresolved DP113 writes are excluded. Source: `lan.py:CONTROLS`, `_set_dp`.

**OBSERVED** — Each write reads status first, requires DP106=false, sends once, and requires a typed matching readback; it does not retry the write blindly. The CLI's bounded nudge attempts Stop/restoration even on cancellation; a remote drive whose direction write fails attempts Stop. **UNKNOWN** — Readback does not guarantee physical movement, fresh skimmer telemetry, or Stop delivery after network loss. Sources: protocol code/tests; SCHEMA.md.

## Device schedules

**OBSERVED** — DP120 is hexadecimal text: count u8, then for each record start minutes u16BE, end minutes u16BE, enabled u8 (0/1). Phone end/enable/add tests and subsequent delete confirmation support this layout. Source: copied schedule watches; `schedule.py`.

**OBSERVED** — The implementation supports existing same-day windows, preserves later entries, rejects malformed data, and checks the original timer before writing. Maximum encoded length is the schema string bound, not a measured firmware capacity. **UNKNOWN** — Overnight/weekdays/timezone/DST, capacity, additional timer-group API use, and WAN-independent execution. Source: schedule codec/tests and SCHEMA.md.

## Connection behavior and limits

**OBSERVED** — HA polls every 30 seconds on one authenticated connection and closes it on unload/HA stop. Failures discard the session so later reads can reconnect. Many earlier short sessions preceded resets; the same key worked again after a gateway restart and Wi-Fi recovery. Sources: coordinator/client and recorded recovery observations.

**UNKNOWN** — Reset cause, concurrent-client limits, long-term reliability, other firmware/units, the gateway-to-skimmer radio protocol, and WAN-independent operation. The shared connection is an engineering choice, not a demonstrated firmware fix.
