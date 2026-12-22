#!/usr/bin/env bash
# Runs on a real Android emulator in CI: installs the APK, opens the app, taps the boxes on the
# birth details page as a person would and checks that the on-screen keyboard opens.
# Screenshots and the app's log go to device-shots/ for review.
set -uo pipefail
APK=${1:-astro.apk}
PKG=io.github.vishpro.astro
OUT=device-shots
mkdir -p "$OUT"
shot() { adb exec-out screencap -p > "$OUT/$1.png"; }
kb_shown() { adb shell dumpsys input_method | grep -q "mInputShown=true"; }

adb install -r "$APK" || { echo "install failed"; exit 1; }
adb logcat -c
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null
# First start unpacks Python and the rules; wait for the app window, then for the page to draw.
for i in $(seq 1 90); do
  adb shell dumpsys window | grep -q "mCurrentFocus.*$PKG" && break
  sleep 2
done
sleep 25
shot 01_start
adb shell pidof "$PKG" >/dev/null || { echo "app is not running"; adb logcat -d > "$OUT/logcat.txt"; exit 1; }

read -r W H < <(adb shell wm size | tail -1 | sed -E 's/.*: ([0-9]+)x([0-9]+).*/\1 \2/')
echo "screen ${W}x${H}"
# The name box is the first box on the page; find it by tapping down the middle of the screen.
found=""
for pct in 22 24 26 28 30 32 34 36 38 40; do
  y=$((H * pct / 100))
  adb shell input tap $((W / 2)) "$y"
  sleep 2
  if kb_shown; then found=$y; break; fi
done
shot 02_after_tap
if [ -z "$found" ]; then
  echo "FAIL: the keyboard did not open after tapping the boxes"
  adb logcat -d > "$OUT/logcat.txt"
  exit 1
fi
echo "keyboard opened after a tap at y=$found"
adb shell input text "Test"
sleep 2
shot 03_typed_name
adb shell input keyevent 4   # hide the keyboard
sleep 2
# Day box: a little below the name box, at the left.
adb shell input tap $((W * 20 / 100)) $((found + H * 9 / 100))
sleep 2
if kb_shown; then echo "keyboard opened for the day box"; else echo "WARN: day box tap did not open the keyboard"; fi
adb shell input text "14"
sleep 2
shot 04_typed_day
adb logcat -d -s python:I > "$OUT/python_log.txt" || true
adb shell pidof "$PKG" >/dev/null || { echo "FAIL: app closed during the test"; exit 1; }
echo "device test passed"
