#!/bin/bash
# Tries the program with a pretend clock. Never touches the real time.
cd "$(dirname "$(readlink -f "$0")")"; d=$(mktemp -d); trap 'rm -r "$d"' EXIT; bad=0
try() { local want=$1 name=$2 t=$3 set=$4 got; mkdir -p "$d/rtc1"; echo "$name" > "$d/rtc1/name"; echo "$t" > "$d/rtc1/since_epoch"; rm -f "$d/set"
  got=$(EYELINUX_RTC=$d EYELINUX_SET="$d/fake" sh ./eyelinux-time)
  if [[ $got == $want ]] && { [ $set = yes ] && [ "$(cat "$d/set" 2> /dev/null)" = "@$t" ] || { [ $set = no ] && [ ! -e "$d/set" ]; }; }; then echo "ok   $got"; else echo "BAD  wanted '$want' set=$set, got '$got' set=$(cat "$d/set" 2> /dev/null)"; bad=1; fi; }
printf '#!/bin/sh\necho "$1" > "%s/set"\n' "$d" > "$d/fake"; chmod +x "$d/fake"; n=$(date +%s); A='apple-pmu-rtc x'
try 'time moved forward*' "$A" $((n + 28800)) yes          # a night switched off
try 'time kept*' "$A" $((n - 7)) no                        # a little slow, as here
try 'time kept*' "$A" 5 no                                 # reset by an empty battery
try 'ignored*' "$A" $((n + 99999999)) no                   # nonsense far ahead
try 'no usable*' "$A" 'junk' no
try 'no usable*' "$A" '' no
try 'no usable*' 'some-other-clock' $((n + 28800)) no
rm -r "$d/rtc1"; got=$(EYELINUX_RTC=$d EYELINUX_SET="$d/fake" sh ./eyelinux-time); [[ $got == 'no usable'* ]] && echo "ok   no clock at all: $got" || { echo "BAD  $got"; bad=1; }
exit $bad
