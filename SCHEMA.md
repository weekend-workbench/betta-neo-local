# BettaBot live data model and controlled mapping

**OBSERVED** — Runtime capture from the logged-in app, after reopening it. No APK decompilation or static model reconstruction was used for this pass. No control was changed during Pass 1; later controlled actions are documented below.

**OBSERVED** — productId: `jz8dbq29h3vwyekb`.

**OBSERVED** — Live `DeviceBean` capability flags: BLE **true**, LAN **true**, MQTT **true**. Source: `isHasBleCommunication()`, `isHasLanCommunication()`, `isHasMqttCommunication()`.

**OBSERVED** — `parentId`, `parentDevId`, and `nodeId` were empty in the captured SDK record. The app's device-list screen displayed a gateway with a Betta entry beneath it. No identifier values are included. **UNKNOWN** — A separate Tuya subdevice record was not captured. **OBSERVED** — The implemented gateway LAN path accepted status/control requests without a cid; this does not establish routing for other device records. Source: filtered owner-local live capture (not published); `custom_components/betta_neo/lan.py`. The visible grouping alone does not establish that commands need a `cid`.

**OBSERVED** — 35 schema entries; all 35 IDs were present in the Pass 1 snapshot's `dps` object. Schema IDs absent from that snapshot: **none**. Later status responses may omit fields; this is not a current availability claim.

**OBSERVED** — Source snapshot: post-reload SDK capture (owner-local, not published), timestamp `2026-10-23T12:42:06.114Z`; `DeviceBean.getSchema()`, `getSchemaMap()`, and `getDps()`. The capture also records `setDps` and `setSchema` calls during app startup.

**OBSERVED** — Blank property cells mean that the schema did not supply that property. The type column uses `property.type`; the schema entry wrapper type is `obj`. Schema strings retain their original spelling and language.

**OBSERVED** — Current-value cells for identification/location fields 101, 105, 107, 109, 110, and 114 are left blank; these DPs are present, not missing. The current-value column retains the original Pass 1 snapshot. Meaning/evidence cells now include the controlled Pass 2 observations where available; blank meanings remain unresolved.

| confidence | dpId | code | type | mode (ro/rw/wr) | min | max | step | scale | unit | enum/range | current value | schema name if any | meaning | evidence |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| OBSERVED | 2 | switch_go | bool | rw |  |  |  |  |  |  | false | 标志_无效 |  | schema[0]; dps["2"] |
| OBSERVED | 3 | mode | enum | rw |  |  |  |  |  | ["standby","random","smart","wall_follow","mop","spiral","left_spiral","right_spiral","left_bow","right_bow","partial_bow","chargego"] | standby | 模式_无效 |  | schema[1]; dps["3"] |
| OBSERVED | 5 | status | enum | ro |  |  |  |  |  | ["standby","smart_clean","wall_clean","spot_clean","mop_clean","goto_charge","charging","charge_done","paused","cleaning","sleep"] | standby | 状态_无效 |  | schema[2]; dps["5"] |
| OBSERVED | 101 | dev_SN | string | rw |  |  |  |  |  | {"maxlen":255} |  | SN |  | schema[3]; dps["101"] |
| OBSERVED | 102 | dev_software_version | string | rw |  |  |  |  |  | {"maxlen":255} | 0100.01.00 | 设备版本 |  | schema[4]; dps["102"] |
| OBSERVED | 103 | switch_onoff | bool | ro |  |  |  |  |  |  | true | 开关挡位 |  | schema[5]; dps["103"] |
| OBSERVED | 104 | gateway_local_time | value | ro | 0 | 1440 | 1 | 0 |  |  | 459 | 网关本地时间 |  | schema[6]; dps["104"] |
| OBSERVED | 105 | dev_nickname | string | rw |  |  |  |  |  | {"maxlen":255} |  | 子设备昵称 |  | schema[7]; dps["105"] |
| OBSERVED | 106 | dev_offline_flag | bool | rw |  |  |  |  |  |  | false | 子设备离线标志 |  | schema[8]; dps["106"] |
| OBSERVED | 107 | gateway_sn | string | rw |  |  |  |  |  | {"maxlen":255} |  | 网关SN |  | schema[9]; dps["107"] |
| OBSERVED | 108 | gw_software_version | string | rw |  |  |  |  |  | {"maxlen":255} | 0100.01.00 | 网关版本 |  | schema[10]; dps["108"] |
| OBSERVED | 109 | country | string | rw |  |  |  |  |  | {"maxlen":255} |  | 国家 |  | schema[11]; dps["109"] |
| OBSERVED | 110 | zip_code | string | rw |  |  |  |  |  | {"maxlen":255} |  | 邮编 |  | schema[12]; dps["110"] |
| OBSERVED | 111 | bettery | value | rw | 0 | 100 | 1 | 0 | hr |  | 8 | 当前电量 | Remaining battery time (hours) | Schema name/unit; app readout; passive LAN watch increased 14 to 15 hours without a battery-control action |
| OBSERVED | 112 | pool_temp_s | value | rw | -400 | 1000 | 1 | 1 | ℃ |  | 170 | 泳池水温 | Pool temperature (Celsius) | Schema name, unit ℃, scale 1; paired temperature values changed during passive monitoring |
| OBSERVED | 113 | dev_smart_time | value | rw | 0 | 1440 | 1 | 0 | 分钟 |  | 0 | 智能计划时间 |  | schema[15]; dps["113"] |
| OBSERVED | 114 | account_uid | string | rw |  |  |  |  |  | {"maxlen":255} |  | 账户名UID |  | schema[16]; dps["114"] |
| OBSERVED | 115 | dev_fault | bitmap | ro |  |  |  |  |  | {"label":["impeller_motor_err","left_motor_err","right_motor_err"],"maxlen":3} | 0 | 子设备异常 | Fault bitmap; individual bits UNKNOWN | Schema name/maxlen/labels; captured value stayed zero; no individual fault transition was induced |
| OBSERVED | 116 | dev_sun_energy_efficiency | value | rw | 0 | 100 | 1 | 0 | % |  | 0 | 太阳能效率 | Solar efficiency (%) | Schema name/unit; passive watch observed 6→7→6 with no solar-control action |
| OBSERVED | 117 | app_online_state | bool | rw |  |  |  |  |  |  | true | 网关通信状态 |  | schema[19]; dps["117"] |
| OBSERVED | 118 | dev_upgrade_state | enum | rw |  |  |  |  |  | ["no_upgrade","upgrading","upgrade_ok","upgrade_fail"] | no_upgrade | 子设备固件更新状态 |  | schema[20]; dps["118"] |
| OBSERVED | 119 | dev_rst | bool | rw |  |  |  |  |  |  | false | 重置设备 |  | schema[21]; dps["119"] |
| OBSERVED | 120 | dev_timer | string | rw |  |  |  |  |  | {"maxlen":255} | 010365036601 | 定时器 | Schedule entries: count, start/end minutes, enabled | Phone end-time edit changed 010365036601→010365036701; LAN restored the exact original and phone confirmed it; Enabled off changed final 01→00 |
| OBSERVED | 121 | dev_add_flag | bool | rw |  |  |  |  |  |  | true | 子设备已配对标志 |  | schema[23]; dps["121"] |
| OBSERVED | 122 | dev_mode | enum | rw |  |  |  |  |  | ["continuous","schedule","smart"] | continuous | 设备模式 | Operating mode | Local CONTROL_NEW set continuous→smart→continuous; readback confirmed; Smart also changed DP123 paused→running. Phone later showed Schedule while DP122=schedule |
| OBSERVED | 123 | dev_ctrl | enum | rw |  |  |  |  |  | ["running","paused","stop"] | paused | 设备状态 | Operating state / Start-Pause-Stop report | Local CONTROL_NEW and readbacks confirmed paused→running→paused→stop→paused; no independent physical-motion observation |
| OBSERVED | 125 | dev_pool_h | value | rw | -1000 | 2200 | 1 | 1 | ℉ |  | 620 | 泳池水温华氏 | Pool temperature (Fahrenheit) | Schema name/unit ℉ and scale 1; paired with DP112 in passive updates |
| OBSERVED | 126 | dev_temp_unit | bool | rw |  |  |  |  |  |  | true | 摄氏华氏切换标志 | Temperature-unit flag; boolean polarity UNKNOWN | Local false→true write/readback test restored original true; no paired UI unit-toggle observation |
| OBSERVED | 127 | dev_direction | enum | rw |  |  |  |  |  | ["forward_ok","backward_ok","forward_err","backward_err","stop","stop_err"] | stop | 设备上下方向 | Remote top/bottom report | Phone top: stop→forward_ok→stop after middle Stop; phone bottom: stop→backward_ok→stop after middle Stop |
| OBSERVED | 128 | dev_pair_result | bool | rw |  |  |  |  |  |  | false | 配对结果 |  | schema[29]; dps["128"] |
| OBSERVED | 129 | exit_remote_ctrl | bool | rw |  |  |  |  |  |  | true | 是否退出遥控模式 | Remote-control exit flag | Schema name 是否退出遥控模式; leaving Remote Control during phone navigation changed false→true, with DP130 returning to stop |
| OBSERVED | 130 | left_right | enum | rw |  |  |  |  |  | ["left_ok","right_ok","left_err","right_err","stop","stop_err"] | stop | 设备左右方向 | Left/right turn result; not a current-motion sensor. HA writes `stop` to release a held turn (0.3.0) | Phone left taps changed stop→left_ok; right taps changed left_ok→right_ok. User reported automatic return to Stop; LAN retained the result until leaving Remote Control |
| OBSERVED | 131 | charger | bool | ro |  |  |  |  |  |  | true | 充电状态 | Charging-state flag | Schema name 充电状态 and boolean type; true in captured snapshot; physical charging source not identified |
| OBSERVED | 132 | max_battary | value | ro | 0 | 100 | 1 | 0 | hr |  | 24 | 最大电量时长 | Maximum battery duration (hours) | Schema name 最大电量时长; literal unit hr; no percentage conversion |
| OBSERVED | 133 | gw_weather | string | ro |  |  |  |  |  | {"maxlen":255} | sun | 设备天气 |  | schema[34]; dps["133"] |

## Remaining checks

- **OBSERVED** — The tested multiple-entry layout is documented below. **UNKNOWN** — Timer execution without WAN access has not been observed.
- **UNKNOWN** — Fault-bit behavior remains untested; schema labels are not a decoded bitmap.
- **UNKNOWN** — The temperature-unit boolean polarity has not been confirmed with a paired UI change.
- **UNKNOWN** — Physical-motion confirmation is separate from command/status readbacks.

## Controls still needing hand taps

No additional phone taps are required for the implemented subset. The temporary second entry was added/deleted and its absence confirmed after restart. See the final remaining-checks section for physical verification and unresolved properties.

## Capture status

**OBSERVED** — The detailed animation/control page rendered after reopening the app. The captured screen shows Continuous, Paused, an 8 hrs battery readout, and Schedule Setting/Remote Control entries. Source: owner-local app screenshot (not published).

**OBSERVED** — The runtime request-name hook observed `m.life.my.group.device.list` during reopening. This differs from the static baseline's `thing.m.my.group.device.list` spelling. Source: owner-local runtime capture (`api-name-used` events from `ThingApiParams.getApiName()`), not published.

**UNKNOWN** — The parsed API response body itself was not captured. Frida reattachments failed, the app and instrumentation processes disappeared, and the emulator uptime reset during follow-up attempts. Restarting the existing instrumentation server was approved, but did not produce a successful response capture. The cause of the emulator restarts was not established. The table is an observed post-reload SDK-object snapshot, not a claimed captured HTTP response or confirmed `getHomeDetail` callback result.

**UNKNOWN** — No `thing.m.product.thing.model` request or parsed result was captured. No claim is made that the app never requests it, including under another action name.

**OBSERVED** — At the Pass 1 handoff, no control had been changed. The implemented Pass 2 subset is complete; the controlled writes and their readback limits are documented below. Schema `rw` alone remains insufficient evidence for exposing a control.

**OBSERVED** — The final awake emulator screenshot shows the Android launcher, not the control panel. Earlier rendering recovery did not establish a lasting fix. Source: owner-local emulator screenshot (not published).

## Pass 2 progress

**OBSERVED** — Runtime evidence comes from filtered owner-local logs (not published): pass2 controls, phone watch, schedule watch, and timer-restore captures. The watcher records changed DPs with UTC timestamps; identification/location values are excluded. Polling was approximately every two seconds, so repeated short turns may not produce separate recorded transitions.

**OBSERVED** — The phone's Remote Control screen has top, bottom, left, right, and middle Stop controls, as reported by the tester. No speed or dock control was reported on that screen. This does not establish what other product variants support.

**OBSERVED** — The tester reported that the top control remains engaged until Stop, while left/right taps returned to Stop on their own. The left/right LAN value retained the last turn result. Middle Stop, while DP127 was already stop, did not reset DP130; leaving Remote Control later did.

**OBSERVED** — The phone showed an enabled 2:29–2:30 PM schedule. Editing only its end to 2:31 PM changed DP120. Restoring the prior DP120 over LAN restored the original times on the phone. Disabling the slider changed the final byte from 01 to 00. Local restoration then returned the original enabled timer string. Adding a second enabled entry increased the count from 1 to 2 and appended its five-byte record. The tester deleted it; post-restart readback confirmed the original single entry remains.

**UNKNOWN** — No API watcher captured timer-group requests. A DP120 change establishes DP-based configuration updates; it does not prove that the app makes no additional cloud calls or that schedule execution remains correct with WAN access blocked.

**OBSERVED** — Initial Betta Neo Local 0.1.0 deployment loaded 14 entities on a Home Assistant 2026.9.4 test instance; configuration, authenticated reads, updates, and HA Pause succeeded. The later result is recorded below.

## Schedule layout and gateway recovery

**OBSERVED** — DP120 hexadecimal text contains one count byte, followed by five bytes per entry: start minutes as u16 big-endian, end minutes as u16 big-endian, enabled as u8. Phone end edit, Enabled toggle, and temporary second-entry addition isolated those fields. Deletion was confirmed by the later baseline, not by a captured deletion transition. Sources: owner-local filtered captures (not published).

**UNKNOWN** — Weekdays, overnight support, timezone/DST behavior, firmware capacity, and timer-group API behavior are not established. A DP-based update does not establish execution with WAN blocked.

**OBSERVED** — LAN sessions began resetting during testing. Phone/emulator closure did not restore authentication. After the gateway was restarted and its Wi-Fi reconnected, the same key worked. Some post-boot fields were missing or stale: DP129 was absent, while direction reports retained values. Source: owner-local post-boot capture (not published).

**UNKNOWN** — The cause of the resets is unresolved. Reducing handshakes by sharing a connection is an engineering mitigation; it is not proof of a firmware session leak or a concurrent-client limit.

**OBSERVED** — The independent persistent client confirmed Stop, Pause, a one-minute schedule-end edit and restoration, disable and restore, and a short forward/Stop sequence. Four subsequent reads over one minute reused the same authenticated connection with eight-second heartbeats. Final readback confirmed Continuous, Paused, remote Stop/exited, and the original enabled single schedule. Source: owner-local verified-controls capture (not published).

**UNKNOWN** — Physical movement was not independently verified during the local command test. Long-term stability and WAN-independent operation remain untested.

## Home Assistant development result

**OBSERVED** — Betta Neo Local 0.2.0 loaded on a Home Assistant 2026.9.4 test instance with 21 available entities. HA actions changed the first schedule's end minute and restored it, switched Enabled off/on, executed a bounded forward command with Stop cleanup, and confirmed Pause. Final HA values were Continuous/Paused and the original enabled time window. Automatic polling was restored after troubleshooting. Sources: owner-local validation records (not published).

**OBSERVED** — 26 automated tests passed on HA 2026.9.4. Coverage includes fake-gateway authentication/frame validation, persistent connection reuse and cleanup, control guards, cancellation Stop cleanup, post-boot missing remote flag handling, timer parsing/preservation, configuration/reauthentication/reconfiguration, entity scaling, availability, and HA service routing. Sources: `tests/`, owner-local test log (not published).

**OBSERVED** — The component, registries, and local overlay were backed up before the update; the test-instance snapshot was saved. Production configuration was not modified. Sources: owner-local validation records (not published).

## Remaining manual checks

No additional phone taps are required for the implemented subset. **UNKNOWN** — Independent physical confirmation of forward/backward/left/right motion and Stop is still outstanding; gateway state readback is the evidence currently available. Individual fault-bit mapping requires separate naturally occurring fault evidence, not an invented interpretation. Overnight/weekday schedule controls were not demonstrated or exposed. WAN-independent behavior and long-term stability require separate observation.

**OBSERVED** — After saving the test-instance snapshot and restarting it, the integration was loaded, automatic polling enabled, and all 21 entities available. Continuous/Paused and the original enabled schedule remained. No Betta error lines appeared in the inspected final startup log. Sources: Home Assistant WebSocket `get_config`, `get_states`, `config_entries/get`; owner-local log (not published).

## Documentation audit status (2026-10-23)

**OBSERVED — Documentation audit status (2026-10-23):** The test entry remains loaded on HA 2026.9.4 with polling enabled. Skimmer connection is now off: 19 skimmer entities are unavailable, while the connection sensor and gateway firmware remain available. This differs from the successful 21-available-entity snapshot; the reason for the skimmer disconnect is **UNKNOWN**. No device controls were changed during this audit. Sources: owner-local validation record (not published), Home Assistant `get_states` / `config_entries/get`, and the Skimmer connection state. All 17 deployed component source/data files match the local source, verified by SHA-256 comparison.
