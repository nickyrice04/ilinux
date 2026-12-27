#!/bin/bash
# Run on macOS:   sudo bash collect.sh          save the light sensor calibration (a second)
#                 sudo bash collect.sh battery  the same, then measure ten idle minutes on battery
# Uses only what macOS ships with. Changes no setting. sudo is only needed to write to this partition. Writes into the folder "results" next to itself.
# It saves the calibration bytes, power, voltage and screen brightness. No serial number, no name.
cd "$(dirname "$0")" || exit 1; mkdir -p results || { echo "cannot write here"; exit 1; }
[ "$(uname)" = Darwin ] || { echo "this part runs on macOS"; exit 1; }

light() {
  # "CalibrationData" = <hex>. The Linux driver takes 193 bytes (sensor data) or 80 bytes (ready message), nothing else.
  local all hex n
  all=$(ioreg -r -n als -l -w0 | sed -n 's/.*"CalibrationData" *= *<\([0-9a-fA-F]*\)>.*/\1/p' | awk 'length==386 || length==160' | sort -u)
  [ -n "$all" ] || all=$(ioreg -l -w0 | sed -n 's/.*"CalibrationData" *= *<\([0-9a-fA-F]*\)>.*/\1/p' | awk 'length==386 || length==160' | sort -u)
  n=$(printf '%s' "$all" | grep -c .)
  if [ "$n" != 1 ]; then
    echo "NOT SAVED: found $n matching calibrations, expected 1. Sizes seen are in results/light-problem.txt"
    ioreg -l -w0 | grep -E '"[A-Za-z]*Calib[A-Za-z]*" = <' | sed 's/ = <\([0-9a-fA-F]*\)>.*/ \1/' | awk '{print $(NF-1), length($NF)/2 " bytes"}' > results/light-problem.txt; return 1
  fi
  hex=$all; printf '%s' "$hex" | xxd -r -p > results/aop-als-cal.bin
  [ "$(xxd -p results/aop-als-cal.bin | tr -d '\n')" = "$(printf '%s' "$hex" | tr A-F a-f)" ] || { rm -f results/aop-als-cal.bin; echo "NOT SAVED: the file did not read back the same"; return 1; }
  echo "light sensor: saved $((${#hex} / 2)) bytes"
}

field() { printf '%s\n' "$1" | sed -n "s/^[ |]*\"$2\" = \(.*\)$/\1/p" | head -1; }
battery() {
  local out=results/battery-idle.csv b v i load nits t end
  b=$(ioreg -r -c AppleSmartBattery -w0); [ "$(field "$b" ExternalConnected)" = No ] || { echo "Unplug the charger first, then run this again."; return 1; }
  sw_vers -productVersion > results/macos.txt; pmset -g | grep -iE 'lowpowermode|powermode' >> results/macos.txt
  echo "seconds,milliamps,millivolts,system_load_mw,brightness_raw,charge_mah" > $out
  echo "Ten minutes. Close other programs, leave the lid open and do not touch anything."
  t=$(date +%s); end=$((t + 630))
  caffeinate -d -i -t 640 & 
  sleep 30      # let the desktop settle
  while [ "$(date +%s)" -lt $end ]; do
    b=$(ioreg -r -c AppleSmartBattery -w0)
    [ "$(field "$b" ExternalConnected)" = No ] || { echo "The charger was connected. Stopped."; mv $out results/battery-stopped.csv; kill %1 2>/dev/null; return 1; }
    i=$(field "$b" InstantAmperage); i=$((${i:-0})); v=$(field "$b" Voltage)      # bash turns the unsigned number back into a negative one
    load=$(printf '%s\n' "$b" | sed -n 's/.*"SystemLoad"=\([0-9]*\).*/\1/p' | head -1)
    nits=$(ioreg -r -c IOMobileFramebufferShim -w0 -d 1 | sed -n 's/.*"IOMFBBrightnessLevel" = \([0-9]*\).*/\1/p' | sort -n | tail -1)
    echo "$(($(date +%s) - t)),$i,$v,$load,$nits,$(field "$b" AppleRawCurrentCapacity)" >> $out; sleep 10
  done
  kill %1 2>/dev/null
  awk -F, 'NR>1 && $2<0 {w-=$2*$3/1e6; n++} NR>1 && $4>0 {l+=$4/1e3; m++} END {if (n) printf "battery: %.2f W from current, %d readings", w/n, n; if (m) printf "; %.2f W system load", l/m; print ""}' $out | tee results/battery-idle.txt
}
light; a=$?; b=0; if [ "${1:-}" = battery ]; then battery; b=$?; fi
sync; [ $a = 0 ] && [ $b = 0 ] && echo "All done. You can go back to Linux." || { echo "Something is missing, see above. Going back to Linux is safe."; exit 1; }
