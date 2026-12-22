#!/usr/bin/env bash
# Runs on a real Android emulator in CI: installs the APK, opens the app, taps the boxes on the
# birth details page as a person would and checks that the on-screen keyboard opens.
# Screenshots and the app's log go to device-shots/; key facts are printed to the job log.
set -uo pipefail
APK=${1:-astro.apk}
PKG=io.github.vishpro.astro
OUT=device-shots
mkdir -p "$OUT"
shot() { adb exec-out screencap -p > "$OUT/$1.png"; }
kb_shown() { adb shell dumpsys input_method | grep -qE "mInputShown=true|mIsInputViewShown=true"; }
pylog() { adb logcat -d -s python:I | tail -n "${1:-30}"; }

adb install -r "$APK" || { echo "install failed"; exit 1; }
adb logcat -c
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null
# First start unpacks Python and the rules (slow on an emulator that translates ARM code).
ready=""
for i in $(seq 1 120); do
  if adb logcat -d -s python:I | grep -q "Start application main loop"; then ready=yes; break; fi
  sleep 3
done
echo "app main loop started: ${ready:-no} after about $((i * 3)) s"
echo "device ABIs: $(adb shell getprop ro.product.cpu.abilist)"
sleep 8
shot 01_start
echo "--- python log ---"; pylog 40; echo "---"
if ! adb shell pidof "$PKG" >/dev/null; then
  echo "FAIL: app is not running"; echo "--- crash log ---"
  adb logcat -d -b crash | tail -n 60
  adb logcat -d -s AndroidRuntime:E DEBUG:F libc:F | tail -n 40
  adb logcat -d > "$OUT/logcat.txt"; exit 1
fi
[ -n "$ready" ] || { echo "FAIL: app never reached its main loop"; adb logcat -d > "$OUT/logcat.txt"; exit 1; }

read -r W H < <(adb shell wm size | tail -1 | sed -E 's/.*: ([0-9]+)x([0-9]+).*/\1 \2/')
echo "screen ${W}x${H}; density $(adb shell wm density | tail -1)"
adb shell dumpsys input_method | grep -iE "shown|mCurFocusedWindow|mServedView" | head -5
found=""
for pct in 22 24 26 28 30 32 34 36 38 40 42 44; do
  y=$((H * pct / 100))
  adb shell input tap $((W / 2)) "$y"
  sleep 3
  if kb_shown; then found=$y; break; fi
done
shot 02_after_tap
echo "after taps:"; adb shell dumpsys input_method | grep -iE "shown" | head -5
if [ -z "$found" ]; then
  echo "FAIL: the keyboard did not open after tapping the boxes"
  pylog 40
  adb logcat -d > "$OUT/logcat.txt"
  exit 1
fi
echo "keyboard opened after a tap at y=$found"
adb shell input text "Test"
sleep 2
shot 03_typed_name
adb shell input keyevent 4   # hide the keyboard
sleep 2
adb shell input tap $((W * 20 / 100)) $((found + H * 9 / 100))
sleep 3
if kb_shown; then echo "keyboard opened for the day box"; else echo "WARN: day box tap did not open the keyboard"; fi
adb shell input text "14"
sleep 2
shot 04_typed_day
pylog 20
adb shell pidof "$PKG" >/dev/null || { echo "FAIL: app closed during the test"; exit 1; }
echo "device test passed"
