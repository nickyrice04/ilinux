#!/bin/bash
# collect.sh with stand-ins for the Mac's own commands, then install.sh into a make-believe folder. Touches nothing else.
cd "$(dirname "$(readlink -f "$0")")"; W=$PWD/work; rm -rf "$W"; mkdir -p "$W/bin" "$W/mac"; trap 'rm -rf "$W"' EXIT; bad=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "BAD  $1"; bad=1; fi; }
mk() { printf '#!/bin/bash\n%s\n' "$2" > "$W/bin/$1"; chmod +x "$W/bin/$1"; }
mk uname 'echo Darwin'; mk caffeinate 'exec /usr/bin/sleep 60'; mk sleep ':'; mk sw_vers 'echo 27.2'; mk pmset 'echo " lowpowermode         0"'
mk date 'n=$(cat '"$W"'/t 2>/dev/null || echo 1000); n=$((n+4)); echo $n > '"$W"'/t; echo $n'
hex() { python3 -c "print(bytes((i*7+$2)%256 for i in range($1)).hex())"; }
export H1=$(hex 193 3) H2=$(hex 193 9) SMALL=$(hex 24 1) AC=No
mk ioreg 'case "$*" in
*"-n als"*) [ -n "$NOALS" ] || { echo "+-o als  <class AppleARMIODevice>"; echo "  |   \"IOName\" = \"als\""; echo "      \"CalibrationData\" = <$H1>"; [ -z "$TWO" ] || echo "      \"CalibrationData\" = <$H2>"; echo "      \"CalibrationData\" = <$SMALL>"; } ;;
*AppleSmartBattery*) echo "+-o AppleSmartBattery  <class AppleSmartBattery>"; echo "      \"ExternalConnected\" = $AC"; echo "      \"InstantAmperage\" = 18446744073709551016"; echo "      \"Voltage\" = 12000"; echo "      \"PowerTelemetryData\" = {\"SystemPowerIn\"=0,\"SystemLoad\"=7300,\"X\"=1}"; echo "      \"AppleRawCurrentCapacity\" = 7000" ;;
*Framebuffer*) echo "      \"IOMFBBrightnessLevel\" = 13762560" ;;
*) [ -z "$NOALS" ] || echo "      \"GyroCalibrationData\" = <$SMALL>" ;;
esac'
run() { rm -rf "$W/mac/results"; cp collect.sh "$W/mac/"; PATH=$W/bin:$PATH bash "$W/mac/collect.sh" "$@" > "$W/out" 2>&1; }
R=$W/mac/results
run; r=$?; ok "saves the calibration" '[ $r = 0 ] && [ "$(xxd -p $R/aop-als-cal.bin | tr -d "\n")" = "$H1" ] && grep -q "^All done" $W/out'
TWO=1 run; r=$?; ok "two different calibrations: saves none and says so" '[ $r = 1 ] && [ ! -e $R/aop-als-cal.bin ] && grep -q "NOT SAVED" $W/out'
NOALS=1 run; r=$?; ok "none found: lists names and sizes only" '[ $r = 1 ] && grep -q "24 bytes" $R/light-problem.txt && ! grep -q "$SMALL" $R/light-problem.txt'
AC=Yes run battery; r=$?; ok "battery test refuses while charging" '[ $r = 1 ] && grep -q "Unplug" $W/out && [ -e $R/aop-als-cal.bin ]'
run battery; r=$?; ok "battery test: 600 mA at 12 V is 7.20 W" '[ $r = 0 ] && grep -q "battery: 7.20 W" $R/battery-idle.txt && grep -q "7.30 W system load" $R/battery-idle.txt && grep -q ",13762560,7000$" $R/battery-idle.csv'
cp install.sh "$W/"; export FW=$W/fw/aop-als-cal.bin RES=$R SUDO=; mkdir -p "$W/fw"
ok "installs on Linux" '"$W/install.sh" > $W/out && cmp -s $FW $R/aop-als-cal.bin && grep -q "7.20 W" $W/out'; ok "again is harmless" '"$W/install.sh" > /dev/null'
ok "undo removes it" '"$W/install.sh" undo > /dev/null && [ ! -e $FW ]'; echo x > "$FW"; ok "never overwrites a different file" '! "$W/install.sh" > /dev/null && [ "$(cat $FW)" = x ]'; rm "$FW"
echo short > "$R/aop-als-cal.bin"; ok "refuses a wrong size" '! "$W/install.sh" > /dev/null && [ ! -e $FW ]'
[ $bad = 0 ] && echo OK || { cat "$W/out"; echo FAILED; exit 1; }
