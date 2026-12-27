export HYPRLAND_NO_CRASHREPORTER=1 HOME=/tmp/home XDG_RUNTIME_DIR=/run/lab XDG_CONFIG_HOME=/tmp/home/.config HYPRLAND_NO_SD_NOTIFY=1 HYPRLAND_NO_SD_VARS=1; unset WAYLAND_DISPLAY DISPLAY DBUS_SESSION_BUS_ADDRESS HYPRLAND_INSTANCE_SIGNATURE
mkdir -p $HOME/.config/hypr; chmod 700 /run/lab
printf 'monitor=,1280x720@60,0x0,1\nxwayland {\n enabled = false\n}\nmisc {\n disable_hyprland_logo = true\n}\n' > $HOME/.config/hypr/hyprland.conf
LD_LIBRARY_PATH=/mnt/cage/lib WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128 /mnt/cage-test -- sh -c 'echo $WAYLAND_DISPLAY > /run/lab/outer; exec sleep 99' >/tmp/cage.log 2>&1 &
for i in $(seq 50); do [ -s /run/lab/outer ] && break; sleep .1; done; O=$(cat /run/lab/outer)
WAYLAND_DISPLAY=$O Hyprland --config $HOME/.config/hypr/hyprland.conf >/tmp/hypr.log 2>&1 & H=$!
for i in $(seq 100); do S=$(ls /run/lab | grep -E '^wayland-[0-9]+$' | grep -vx "$O" | head -1); [ -n "$S" ] && break; sleep .1; done; [ -n "$S" ] || { tail -4 /tmp/hypr.log; exit 5; }
export HYPRLAND_INSTANCE_SIGNATURE=$(ls /run/lab/hypr | head -1); sleep 1; hyprctl output create headless T1 >/dev/null; sleep 1; WAYLAND_DISPLAY=$S TERM=foot foot -c /dev/null sh -c "sleep 99" >/tmp/foot.log 2>&1 & F=$!; sleep 2
[ -d /proc/$F ] || tail -5 /tmp/foot.log; n() { pgrep -f hyprland-dialog | wc -l; }
echo "check=$CHECK, terminal windows: $(hyprctl clients | grep -c 'class: foot')"; hyprctl keyword misc:enable_anr_dialog $CHECK >/dev/null
kill -STOP $F; sleep 12; echo "  dialogs after 12 s paused: $(n)"; kill -CONT $F; hyprctl keyword misc:enable_anr_dialog true >/dev/null; sleep 17; echo "  dialogs 17 s after resuming: $(n), terminal windows: $(hyprctl clients | grep -c 'class: foot')"
