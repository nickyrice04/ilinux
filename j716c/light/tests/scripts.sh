#!/bin/bash
# apply, check, undo and live-room in a make-believe home and /sys, with stand-ins for systemctl, brightnessctl and pgrep. Touches nothing outside its own folder.
set -u; cd "$(dirname "$(realpath "$0")")/.."; W=$PWD/tests/work-$$; trap 'rm -rf "$W"' EXIT; bad=0; REST=$PWD/../rest/eyelinux-rest
D=$W/sys/bus/iio/devices/iio:device4; mkdir -p "$W/bin" "$W/home/.config/systemd/user" "$W/run" "$D" "$W/sys/class/backlight/apple-panel-bl" "$W/sys/class/leds/kbd_backlight" "$W/out"
echo aop-sensors-als > "$D/name"; : > "$D/in_illuminance_input"; echo x > "$W/home/.config/systemd/user/other.service"
B1=$W/sys/class/backlight/apple-panel-bl; K1=$W/sys/class/leds/kbd_backlight; echo 210 > "$B1/brightness"; echo 600 > "$B1/max_brightness"; echo 0 > "$K1/brightness"; echo 255 > "$K1/max_brightness"; echo 105 > "$W/run/eyelinux-kbdlight.level"
cat > "$W/bin/systemctl" <<'S'
#!/bin/bash
echo "$*" >> "$LIGHT_TEST/calls"
case "$*" in *NSec*) echo 1000000 ;; *is-enabled*|*is-active*) [ -e "$LIGHT_TEST/on" ] ;; *"enable --now"*) touch "$LIGHT_TEST/on" ;; *"disable --now"*) rm -f "$LIGHT_TEST/on" ;; esac
S
cat > "$W/bin/brightnessctl" <<'S'
#!/bin/bash
case $3 in apple-panel-bl) echo "$5" > "$LIGHT_TEST/sys/class/backlight/apple-panel-bl/brightness" ;; kbd_backlight) echo "$5" > "$LIGHT_TEST/sys/class/leds/kbd_backlight/brightness" ;; esac
S
printf '#!/bin/bash\n[ -e "$LIGHT_TEST/other" ]\n' > "$W/bin/pgrep"
cat > "$W/bin/journalctl" <<'S'
#!/bin/bash
[ -e "$LIGHT_TEST/kernel" ] || exec sleep 20
sleep 1; echo "usb 1-1: something else"; echo "iio_aop_als als.5.auto: loaded apple/aop-als-cal.bin after probe"; sleep .6; cat "$LIGHT_TEST/kernel"; exec sleep 20
S
chmod +x "$W/bin/"*
make -s eyelinux-light; export HOME=$W/home PATH=$W/bin:$PATH XDG_RUNTIME_DIR=$W/run LIGHT_TEST=$W LIGHT_WAIT=.1 LIGHT_ENDS=$W/ends.conf LIGHT_OUT=$W/out LIGHT_SPEED=10; b=$HOME/.local/bin/eyelinux-light; u=$HOME/.config/systemd/user/eyelinux-light.service; c=$HOME/.config/eyelinux-light.conf
list() { (cd "$HOME"; find . -type f -exec sha256sum {} + | sort -k2); cat "$B1/brightness"; }
ok() { if eval "$2"; then echo "ok    $1"; else echo "FAIL  $1"; bad=1; fi; }
B=$(list)
ok "apply without a reading refuses kindly and changes nothing" '! ./apply.sh > "$W/say" && grep -q "Not yet: the light sensor gives no reading. It needs its calibration from macOS" "$W/say" && [ "$(list)" = "$B" ] && [ ! -e "$W/calls" ]'
echo 150.5 > "$D/in_illuminance_input"
touch "$W/other"; ok "refuses beside another automatic brightness" '! ./apply.sh >/dev/null && [ "$(list)" = "$B" ]'; rm "$W/other"
mkdir -p "${b%/*}"; echo stranger > "$b"; ok "refuses to overwrite a stranger's file" '! ./apply.sh >/dev/null && [ "$(cat "$b")" = stranger ] && [ ! -e "$W/calls" ]'; rm "$b"; rmdir "${b%/*}"
ok "installs with the built-in curve" './apply.sh > "$W/say" && tail -1 "$W/say" | grep -qx OK && [ -x "$b" ] && [ -f "$u" ] && [ ! -e "$c" ]'; A=$(list)
ok "again changes nothing" './apply.sh | tail -1 | grep -qx OK && [ "$(list)" = "$A" ]'
printf 'dark_lux = 0.8\nroom_lux = 220\nroom_level = 210\n' > "$W/ends.conf"
ok "takes the measured ends" './apply.sh | tail -1 | grep -qx OK && cmp -s "$W/ends.conf" "$c" && ./check.sh | grep -q "150.5 lux"'
echo "keys_off_lux = 300" >> "$c"; ok "keeps an edited curve" './apply.sh | grep -q "kept your edited" && grep -q 300 "$c"'; cp "$W/ends.conf" "$c"
echo curve > "$HOME/.local/state/eyelinux/light/curve"; echo 90 > "$B1/brightness"
ok "undo while the keys rest: exact files and screen level from before, keys left to eyelinux-kbdlight" './undo.sh | grep -qx Undone. && [ "$(list)" = "$B" ] && [ "$(cat "$K1/brightness")" = 0 ]'
rm "$W/run/eyelinux-kbdlight.level"; echo 105 > "$K1/brightness"; ./apply.sh >/dev/null; echo 0 > "$K1/brightness"; ok "undo in a bright room: the keys get their light back" './undo.sh | grep -qx Undone. && [ "$(cat "$K1/brightness")" = 105 ]'
ok "undo again is harmless, check says not installed" './undo.sh | grep -q "nothing to undo" && ! ./check.sh >/dev/null'
# eyelinux-rest skips every path with "omarchy" in it, as this folder has, so this one tree lies in the runtime folder
R=/run/user/$UID/light-rest-$$; trap 'rm -rf "$R" "$W"' EXIT; mkdir -p "$R/term.scope" "$R/eyelinux-light.service"; echo open > "$W/lid"
ok "lid rest pauses apps, not this service" 'REST_APPS=$R REST_LID=$W/lid "$REST" status > "$W/say"; grep -q term.scope "$W/say" && ! grep -q eyelinux-light "$W/say"'
ok "the service file is valid" '[ -z "$(PATH=/usr/bin systemd-analyze --user verify "$PWD/eyelinux-light.service" 2>&1 | grep -i "eyelinux-light.service" | grep -v "is not executable")" ]'
# live-room.sh, ten times as fast. feed OPEN COVERED: the light during the three parts
feed() { while :; do t=$(( $(date +%s%N) / 1000000 - $1 )); if [ $t -gt 1650 ] && [ $t -lt 2600 ]; then v=$3; else v=$2; fi; echo "$v" > "$D/.n"; mv "$D/.n" "$D/in_illuminance_input"; sleep .02; done; }
room() { rm -rf "$W/out"; feed "$(( $(date +%s%N) / 1000000 ))" "$1" "$2" & local p=$!; sleep .05; ./live-room.sh > "$W/say" 2>&1; local r=$?; kill $p; wait $p 2>/dev/null; return $r; }
ok "live-room: writes the curve's ends" 'room 180.25 0.9 && grep -q "^dark_lux = 0.9" "$W/out/ends.conf" && grep -q "^room_lux = 180.2" "$W/out/ends.conf" && [ -s "$W/out/room.json" ]' || true
ok "live-room: exact zeros while covered are noted" 'room 180.25 0 && grep -q "^zero_is_dark = 1" "$W/out/ends.conf"'
ok "live-room: no difference, no curve" '! room 180.25 170 && [ ! -e "$W/out/ends.conf" ] && grep -q "No clear difference" "$W/say"'
ok "live-room: readings fail half-way: stops" '! room 180.25 "" && [ ! -e "$W/out/ends.conf" ] && grep -q "five failed" "$W/say"'
echo "iio_aop_als als.5.auto: reports not stopped after idle: EIO" > "$W/kernel"; ok "live-room: stops at a kernel message about the sensor" '! room 180.25 0.9 && [ ! -e "$W/out" ] && grep -q "Stopped, the kernel reported something: iio_aop_als als.5.auto: reports not" "$W/say"'
echo "wlan0: something" > "$W/kernel"; ok "live-room: other kernel messages do not matter" 'room 180.25 0.9'; rm "$W/kernel"
ok "live-room: no reading at all: says what to do" '! room "" "" && grep -q "mactrip/install.sh" "$W/say"'
cp "$W/ends.conf" "$c" 2>/dev/null; echo 220 > "$D/in_illuminance_input"
ok "the program accepts such a file" 'EYELINUX_LIGHT_ROOT=$W ./eyelinux-light --show > "$W/say"; grep -Eq "the curve says (209|210|211)" "$W/say"' || cat "$W/say"
[ $bad = 0 ] && echo "all passed" || { echo FAILED; exit 1; }
