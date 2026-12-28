#!/bin/bash
# Private programs in their own slice, a pretend lid, the real script and the real user service manager. Touches no app.
cd "$(dirname "$(readlink -f "$0")")"; W=$(mktemp -d); export REST_KEEP=$W/keep REST_BATTERY=$W/battery REST_LOG=$W/lid.log REST_LID=$W/lid REST_DELAY=2 REST_RETRY=1 REST_UNIT=resttest-svc REST_APPS=/sys/fs/cgroup/user.slice/user-$UID.slice/user@$UID.service/resttest.slice
fail=0; is() { if [ "$2" = "$3" ]; then echo "ok   $1"; else echo "BAD  $1: got '$2', want '$3'"; fail=1; fi; }
app() { systemd-run --user --quiet --scope --collect --slice=resttest.slice --unit="$1" bash -c 'while :; do echo $((++i)) > '"$W/$1"'; sleep .02; done' & }
moves() { local a b; a=$(cat $W/$1); sleep .25; b=$(cat $W/$1); [ "$a" != "$b" ] && echo yes || echo no; }
end() { systemctl --user stop resttest-svc 2>/dev/null; systemctl --user stop resttest.slice; rm -rf "$W" "$XDG_RUNTIME_DIR"/resttest-svc.list*; }; trap end EXIT
mkdir $W/battery; bat() { echo $1 > $W/battery/capacity; echo $2 > $W/battery/temp; echo $(($3/12)) > $W/battery/charge_counter; echo 12000000 > $W/battery/voltage_now; }; bat 80 300 70000000
app resttest-a; app resttest-omarchy; sleep .5; echo open > $W/lid
echo closed > $W/lid; ./eyelinux-rest arm; sleep .8; is "still running during the delay" $(moves resttest-a) yes
sleep 2.6; is "paused after the delay" $(moves resttest-a) no; is "desktop helper keeps running" $(moves resttest-omarchy) yes
is "hung-app check off while paused" "$(hyprctl getoption misc:enable_anr_dialog | head -1)" "bool: false"
t=$(date +%s%N); ./eyelinux-rest thaw stop; echo "     resume call took $(( ($(date +%s%N)-t)/1000000 )) ms"; is "resumed by the lid event" $(moves resttest-a) yes; is "hung-app check back on" "$(hyprctl getoption misc:enable_anr_dialog | head -1)" "bool: true"
sleep .6; echo closed > $W/lid; ./eyelinux-rest arm; sleep 1; echo open > $W/lid; sleep 2.5; is "quick reopen never pauses" $(moves resttest-a) yes; is "service gone after quick reopen" "$(systemctl --user is-active resttest-svc)" inactive
echo closed > $W/lid; ./eyelinux-rest arm; sleep 3.4; is "paused again" $(moves resttest-a) no; echo open > $W/lid; sleep 2.6; is "resumed without any lid event" $(moves resttest-a) yes
sleep .6; echo closed > $W/lid; ./eyelinux-rest arm; sleep 3.4; is "paused before the kill" $(moves resttest-a) no; systemctl --user kill -s KILL resttest-svc; sleep .5; is "resumed after its own service was killed" $(moves resttest-a) yes; is "hung-app check back on after the kill" "$(hyprctl getoption misc:enable_anr_dialog | head -1)" "bool: true"
sleep .3; ./eyelinux-rest arm; sleep .1; ./eyelinux-rest arm; sleep 3.4; is "arming twice still pauses once" $(moves resttest-a) no; systemctl --user stop resttest-svc; is "resumed on service stop" $(moves resttest-a) yes
sleep .5; : > $W/lid.charger; ./eyelinux-rest arm; sleep 3.4; is "pauses with the charger too" $(moves resttest-a) no; rm $W/lid.charger; sleep 2; is "stays paused after unplugging" $(moves resttest-a) no
: > $W/lid.charger; sleep 2.8; is "stays paused when the charger is connected" $(moves resttest-a) no; echo open > $W/lid; sleep 1.6; is "service ends with the lid open" "$(systemctl --user is-active resttest-svc)" inactive
# Keep working with the lid closed
rm -f $W/lid.charger; sleep .5; echo closed > $W/lid; ./eyelinux-rest arm; sleep 3.4; is "control: pauses with the setting off" $(moves resttest-a) no; echo open > $W/lid; ./eyelinux-rest thaw stop; sleep .6; echo on > $W/keep; echo closed > $W/lid; ./eyelinux-rest arm; sleep 3.6; is "keep working: not paused" $(moves resttest-a) yes
bat 21 300 20000000; sleep 1.4; is "keep working at 21%" $(moves resttest-a) yes; bat 20 300 19000000; sleep 1.6; is "paused at 20%" $(moves resttest-a) no
bat 22 300 21000000; sleep 2.4; is "stays paused, no flicker around 20%" $(moves resttest-a) no
: > $W/lid.charger; sleep 2.8; is "charger: works again" $(moves resttest-a) yes; bat 60 300 50000000; rm $W/lid.charger; sleep 1.6; is "charged and unplugged: keeps working" $(moves resttest-a) yes
bat 60 455 50000000; sleep 1.6; is "paused when the battery is too warm" $(moves resttest-a) no; echo open > $W/lid; ./eyelinux-rest thaw stop; is "resumed on opening" $(moves resttest-a) yes
is "log says why" "$(grep -c 'working: battery 80% to 60%.*too warm (45' $W/lid.log)" 1; is "limit forgotten after opening" "$(ls $XDG_RUNTIME_DIR/resttest-svc.list* 2>/dev/null | wc -l)" 0
sleep .6; bat 60 300 50000000; echo closed > $W/lid; ./eyelinux-rest arm; sleep 3.4; is "keeps working the next time" $(moves resttest-a) yes; echo off > $W/keep; sleep 1.8; is "switched off from the phone with the lid closed: pauses" $(moves resttest-a) no; echo open > $W/lid; ./eyelinux-rest thaw stop
[ $fail = 0 ] && echo "all passed" || echo "FAILED"; exit $fail
