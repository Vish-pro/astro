#!/usr/bin/env bash
# Runs on a real Android emulator in CI: installs the APK, opens the app, taps the boxes on the
# birth details page as a person would and checks that the on-screen keyboard opens.
# Screenshots and the app's log go to device-shots/; key facts are printed to the job log.
set -uo pipefail
APK=${1:-astro.apk}
PKG=io.github.vishpro.astro
OUT=device-shots
mkdir -p "$OUT"
# Never let one adb call hang the whole job (an offline device makes adb wait forever).
ADB=$(command -v adb) || { echo "adb not found"; exit 1; }
adb() { if [ "${1:-}" = install ]; then timeout 180 "$ADB" "$@"; else timeout 40 "$ADB" "$@" </dev/null; fi; }
log() { echo "[$(date +%H:%M:%S)] $*"; }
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
for pct in 36 38 40 42 44 46 48 50; do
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
echo "keyboard test passed"

# ---- A tour as a person would use it, for screenshots (made-up details) ----
# Positions are in dp from the top-left of the app, as laid out on a 411 dp wide phone
# (measured with the app's own layout; the Quick personality tile sits above the form).
D=$(adb shell wm density | tail -1 | sed -E 's/.*: ([0-9]+).*/\1/')
TOP=$((24 * D / 160))   # status bar
tapdp() { adb shell input tap "$(awk -v v="$1" -v d="$D" 'BEGIN{printf "%d", v*d/160}')" \
                         "$(awk -v v="$2" -v d="$D" -v t="$TOP" 'BEGIN{printf "%d", t+v*d/160}')"; sleep "${3:-1.5}"; }
hide_kb() { tapdp 205 120 1.5; }   # tap the heading card: the box loses focus, the keyboard goes
adb shell am force-stop "$PKG"; adb logcat -c
adb shell monkey -p "$PKG" -c android.intent.category.LAUNCHER 1 >/dev/null
for i in $(seq 1 60); do adb logcat -d -s python:I | grep -q "Start application main loop" && break; sleep 2; done
sleep 5
tapdp 205.5 332.5; adb shell input text "Test"; sleep 1; shot A_birth_keyboard_open; hide_kb
tapdp 80.7 423; adb shell input text "14"; hide_kb
tapdp 180 423; adb shell input text "03"; hide_kb
tapdp 304.8 423; adb shell input text "1992"; hide_kb
tapdp 75.3 521; adb shell input text "4"; hide_kb
tapdp 189.9 521; adb shell input text "20"; hide_kb
tapdp 346.7 521
tapdp 205.5 637; adb shell input text "Udupi"
# the town box sits low, so the page slides up above the keyboard: close it with Back, not a tap
sleep 1; if kb_shown; then adb shell input keyevent 4; sleep 2; else hide_kb; fi
shot B_birth_filled; log "B_birth_filled taken"
tapdp 205.5 774 3
for i in $(seq 1 40); do adb logcat -d | grep -q "'Today' ready" && break; sleep 2; done
log "home ready after about $((i * 2)) s"
sleep 4
shot C_home; log "C_home taken"
tapdp 34 32 1.5
shot D_side_menu; log "D_side_menu taken"
sleep 3; shot D2_side_menu_later
echo "--- taps so far ---"; adb logcat -d | grep -E "\[Astro" | tail -n 15
tapdp 165 555 3
for i in $(seq 1 60); do adb logcat -d | grep -q "card by card' ready" && break; sleep 2; done
log "year page ready after about $((i * 2)) s"
for i in $(seq 1 30); do adb logcat -d | grep -q "all cards drawn" && break; sleep 2; done
log "all cards drawn after about $((i * 2)) more s"
sleep 4
shot E_year_cards_top; log "E_year_cards_top taken"
adb shell input swipe 540 1900 540 700 600; sleep 3
shot F_year_cards_scrolled
adb shell input swipe 540 1900 540 700 600; sleep 3
shot G_year_cards_more
adb shell input keyevent 4; sleep 4
shot H_back_goes_home; log "H_back_goes_home taken"
tapdp 34 32 4
tapdp 165 855 8
shot I_birth_chart; log "I_birth_chart taken"
log "double tap: open the menu, then two quick taps on Ask a question"
tapdp 34 32 3
X=$(awk -v d="$D" 'BEGIN{printf "%d", 165*d/160}'); Y=$(awk -v d="$D" 'BEGIN{printf "%d", 255*d/160}')
adb shell "input tap $X $Y; input tap $X $Y"   # about half a second apart, as a hurried second tap
sleep 5
shot J_after_double_tap; log "J_after_double_tap taken"
echo "--- double tap result (one page should open, repeats ignored) ---"
adb logcat -d | grep -E "\[Astro" | tail -n 10
echo "--- page timings (tap, then ready) ---"
adb logcat -d | grep -E "\[Astro" | grep -E "ready|page '|pages ready|prepared|tap at" | tail -n 40
echo "--- app steps (Kivy log file) ---"
adb shell run-as "$PKG" sh -c 'cat files/app/.kivy/logs/*.txt' 2>&1 | grep -E "\[Astro|Error|Traceback" | tail -n 60
echo "--- app steps (logcat) ---"
adb logcat -d | grep -E "\[Astro" | tail -n 40
echo "--- python errors during the tour ---"
adb logcat -d -s python:I | grep -iE "traceback|error" | grep -v "copying logo" | tail -n 20 || true
adb shell pidof "$PKG" >/dev/null && echo "app still running after the tour" || echo "WARN: app not running after the tour"
echo "device test passed"
