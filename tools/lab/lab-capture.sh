#!/bin/sh
# Runs INSIDE the android-lab container (copied to /captures by tools.key_recovery).
# Launches BettaBot (or waits for the user to open it), freezes the app's anti-tamper
# :monitor process before it can kill the app, attaches Frida 16.6.6, and writes the
# already-loaded DeviceBean records to a mode-0600 file under /captures.
# Prints status lines only; never prints key values.
#
# Usage: sh /captures/lab-capture.sh launch|wait [load_seconds]
set -u
MODE=${1:-launch}
LOAD=${2:-15}
PKG=bettabot.com.cn
GUEST_CACHE=/data/user/0/$PKG/cache/dk.json
A="adb -s emulator-5554"
server_pid=""
monitor_pid=""

cleanup() {
  [ -n "$monitor_pid" ] && $A shell kill -CONT "$monitor_pid" >/dev/null 2>&1
  $A shell rm -f "$GUEST_CACHE" >/dev/null 2>&1
  $A forward --remove tcp:27042 >/dev/null 2>&1
  # Stop the Frida server this script started: while it runs, :monitor kills the app.
  [ -n "$server_pid" ] && $A shell kill "$server_pid" >/dev/null 2>&1
}
trap cleanup EXIT
fail() { echo "RESULT error=$1"; exit 1; }

$A root >/dev/null 2>&1
$A wait-for-device
[ "$($A shell getprop sys.boot_completed | tr -d '\r')" = 1 ] || fail not-booted
[ "$($A shell id -u | tr -d '\r')" = 0 ] || fail no-root
$A shell pm path $PKG >/dev/null 2>&1 || fail app-not-installed
if ! $A shell test -x /data/local/tmp/frida-server16; then
  $A push /inputs/frida-server16 /data/local/tmp/frida-server16 >/dev/null || fail frida-push
  $A shell chmod 755 /data/local/tmp/frida-server16
fi
if ! $A shell pidof frida-server16 >/dev/null 2>&1; then
  $A shell '/data/local/tmp/frida-server16 -D >/data/local/tmp/frida16.log 2>&1 &'
  for i in $(seq 1 20); do
    server_pid=$($A shell pidof frida-server16 | tr -d '\r')
    [ -n "$server_pid" ] && break
    sleep 0.5
  done
  [ -n "$server_pid" ] || fail frida-server-start
fi
$A forward tcp:27042 tcp:27042 >/dev/null || fail adb-forward

$A shell am force-stop $PKG
if [ "$MODE" = launch ]; then
  $A shell am start -n $PKG/com.smart.ThingSplashActivity >/dev/null 2>&1
  echo "STATUS launched app"
else
  echo "STATUS waiting up to 10 min for the user to open BettaBot"
fi
app=""
for i in $(seq 1 1200); do
  app=$($A shell pidof $PKG | tr -d '\r')
  [ -n "$app" ] && break
  sleep 0.5
done
[ -n "$app" ] || fail app-not-opened
# Freeze the watchdog as soon as it exists (it kills the app ~25 s after launch).
# It can start several seconds after the main process; poll for up to ~20 s.
for i in $(seq 1 80); do
  monitor_pid=$($A shell pidof $PKG:monitor | tr -d '\r')
  [ -n "$monitor_pid" ] && break
  sleep 0.25
done
if [ -n "$monitor_pid" ]; then
  $A shell kill -STOP "$monitor_pid" && echo "STATUS froze monitor"
else
  echo "STATUS no monitor process seen"
fi
echo "STATUS waiting ${LOAD}s for the device list to load"
sleep "$LOAD"
[ -n "$($A shell pidof $PKG | tr -d '\r')" ] || fail app-died
$A shell rm -f "$GUEST_CACHE"
out=$(timeout 40 /opt/frida/bin/frida --realm=native -H 127.0.0.1:27042 -p "$app" \
  -l /captures/capture-device-keys.js -q 2>&1 | grep -aE "CAPTURE_|unable|Failed|Error")
echo "$out" | sed 's/ path=.*//' | sed 's/^/FRIDA /'
count=$(echo "$out" | sed -n 's/.*CAPTURE_WROTE count=\([0-9]*\).*/\1/p' | head -1)
[ -n "$count" ] || fail frida-attach
[ "$count" -gt 0 ] || fail no-devices-loaded
dst=/captures/device-keys-$(date +%Y%m%d-%H%M%S).json
umask 077
$A pull "$GUEST_CACHE" "$dst" >/dev/null 2>&1 || fail pull
chmod 600 "$dst"
echo "RESULT ok count=$count file=$dst"
