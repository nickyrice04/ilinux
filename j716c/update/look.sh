#!/bin/bash
# Inside the invisible desktop: the owner's bar, dock and full screen, as pictures and numbers. $1 = name for the results.
export GSK_RENDERER=cairo QS_DISABLE_FILE_WATCHER=1 QS_NO_RELOAD_POPUP=1; O=/mnt/out; N=$1; bad=0
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; bad=1; fi; }
coproc KB { /mnt/lab/kb; }; read -r x <&${KB[0]}; key() { echo "$1 $2" >&${KB[1]}; read -r x <&${KB[0]}; }
w() { hyprctl clients -j | jq -r 'sort_by(.title)[]|"\(.title)\(.fullscreen)\(.fullscreenClient)@\(.at[0]),\(.at[1]) \(.size[0])x\(.size[1])"' | tr '\n' ' '; }
layers() { hyprctl layers -j | jq -r '.["eDP-1"].levels[][]|"\(.namespace) \(.x),\(.y) \(.w)x\(.h)"' | sort; }
hyprctl dispatch "hl.dsp.focus({monitor=\"eDP-1\"})" >/dev/null; sleep .3; echo "focused: $(hyprctl monitors -j | jq -r '.[]|select(.focused)|.name')"
echo "versions: $(Hyprland --version | head -1 | cut -c1-60) | quickshell $(quickshell --version 2>/dev/null | head -1) | omarchy $(cat /usr/share/omarchy/version 2>/dev/null)"
ok "no Hyprland settings error" '[ -z "$(hyprctl configerrors | tr -d "\n ")" ]'; hyprctl configerrors | head -20
hyprctl dispatch "hl.dsp.exec_cmd(\"env DBUS_SESSION_BUS_ADDRESS='$DBUS_SESSION_BUS_ADDRESS' quickshell -n -p $OMARCHY_PATH/shell > /tmp/qs.log 2>&1\")" >/dev/null
for i in $(seq 60); do layers | grep -q omarchy-bar && break; sleep .25; done; sleep 3
echo "layers at rest:"; layers; ok "bar at the top" 'layers | grep -q "^omarchy-bar 0,0 "'; dock() { magick /mnt/out/$N-desktop.png -crop 1400x90+1028+2140 +repage -unique-colors -format "%w" info:; }
grim -o eDP-1 $O/$N-desktop.png
python3 /mnt/lab/fsclient.py A >/dev/null 2>&1 & sleep 1.2; echo "one window: $(w)"; grim -o eDP-1 $O/$N-window.png
key - 87; sleep .7; echo "F11: $(w)"; layers | grep cutout; ok "full screen stays below the camera" '[[ "$(w)" == *"12@0,32 "* ]]'; ok "black strip covers the camera row" 'layers | grep -q "^eyelinux-cutout 0,0 "'; grim -o eDP-1 $O/$N-fullscreen.png
key - 87; sleep .6; ok "F11 again brings the window back" '[[ "$(w)" == *"00@"* ]]'; layers | grep -q "eyelinux-cutout" && echo "FAIL strip left behind"
grep -aiE "error|failed|cannot|not a type|unavailable" /tmp/qs.log | grep -viE "dbus|bluetooth|network|pipewire|upower" | sort | uniq -c | sort -rn | head -12
[ $bad = 0 ] && echo OK || echo FAILED
