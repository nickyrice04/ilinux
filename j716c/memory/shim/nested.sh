#!/bin/bash
# nested.sh OUT GUARD(0|1) SHM_BYTES GRABS: run the installed Hyprland headless in a private sandbox with its own
# small /dev/shm, fill that filesystem, then ask for keyboard grabs. No window, seat, input device, network or
# owner session is reachable: /run, /tmp, /dev/shm and HOME are private and only the render node is passed in.
set -uo pipefail
OUT=$1; GUARD=$2; SIZE=$3; GRABS=$4; T=$(cd "$(dirname "$0")/../tmp" && pwd); mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
cat > "$OUT/inner.sh" <<'IN'
export HYPRLAND_NO_CRASHREPORTER=1 HOME=/tmp/home XDG_RUNTIME_DIR=/run/lab XDG_CONFIG_HOME=/tmp/home/.config HYPRLAND_NO_SD_NOTIFY=1 HYPRLAND_NO_SD_VARS=1; unset WAYLAND_DISPLAY DISPLAY DBUS_SESSION_BUS_ADDRESS HYPRLAND_INSTANCE_SIGNATURE
mkdir -p $HOME/.config/hypr; chmod 700 /run/lab
printf 'debug {\n disable_logs = false\n enable_stdout_logs = true\n}\nmonitor=,1280x720@60,0x0,1\nxwayland {\n enabled = false\n}\nmisc {\n disable_hyprland_logo = true\n}\nexec-once = /bin/sh -c "cat /proc/self/oom_score_adj > /mnt/out/child_score; env | grep -c LD_PRELOAD > /mnt/out/child_preload; sleep 999"\n' > $HOME/.config/hypr/hyprland.conf
LD_LIBRARY_PATH=/mnt/cage/lib WLR_BACKENDS=headless WLR_LIBINPUT_NO_DEVICES=1 WLR_RENDER_DRM_DEVICE=/dev/dri/renderD128 prlimit --core=1 /mnt/cage-test -- sh -c 'echo $WAYLAND_DISPLAY > /run/lab/outer; exec sleep 999' > /mnt/out/cage.log 2>&1 &
for i in $(seq 50); do [ -s /run/lab/outer ] && break; sleep .1; done; O=$(cat /run/lab/outer)
[ "$GUARD" = 1 ] && P="LD_PRELOAD=/mnt/lab/libhyprshm.so" || P="A=b"
prlimit --core=1 env $P WAYLAND_DISPLAY=$O ${WRAP:-} ${BIN:-Hyprland --config} $HOME/.config/hypr/hyprland.conf > /mnt/out/hyprland.log 2>&1 & H=$!
for i in $(seq 100); do S=$(ls /run/lab 2>/dev/null | grep -E '^wayland-[0-9]+$' | grep -vx "$O" | head -1); [ -n "$S" ] && break; sleep .1; done
[ -z "${S:-}" ] && { echo '{"result":"no socket"}'; tail -5 /mnt/out/hyprland.log; exit 5; }; sleep 1.5; [ -n "${BIN:-}" ] && H=$(pgrep -x Hyprland)
export WAYLAND_DISPLAY=$S; ls -l /proc/$H/fd | grep -oE "/dev/shm/.*" | sed -E "s/-[0-9a-f]{4}.*/.../" > /mnt/out/shmfiles; echo "{\"shm_files_open\":$(ls -l /proc/$H/fd | grep -c /dev/shm/),\"memfd_open\":$(ls -l /proc/$H/fd | grep -c memfd:hyprland-shm),\"score\":$(cat /proc/$H/oom_score_adj),\"shm_used_kb\":$(df --output=used /dev/shm | tail -1)}"
mkfifo /tmp/in; /mnt/lab/kbclient < /tmp/in & C=$!; exec 9> /tmp/in; sleep 1; echo >&9; sleep .5
echo '{"step":"filling /dev/shm"}'; dd if=/dev/zero of=/dev/shm/runaway bs=16k 2>/dev/null; echo "{\"shm_free_kb\":$(df --output=avail /dev/shm | tail -1)}"
for i in $(seq $GRABS); do kill -0 $H 2>/dev/null || break; echo >&9; sleep .05; done; sleep .5
if kill -0 $H 2>/dev/null; then echo '{"result":"compositor alive"}'; else wait $H; echo "{\"result\":\"compositor died\",\"exit\":$?}"; fi
exec 9>&-; kill $C $H 2>/dev/null; sleep .3; kill -9 $H 2>/dev/null; exit 0
IN
systemd-run --user --scope -q -p MemoryMax=2G -p MemorySwapMax=0 -p TasksMax=256 -- timeout 40 bwrap --unshare-pid --unshare-net --unshare-ipc --die-with-parent --ro-bind / / --proc /proc --dev /dev --dev-bind /dev/dri/renderD128 /dev/dri/renderD128 --size $SIZE --tmpfs /dev/shm --size 67108864 --tmpfs /tmp --size 16777216 --tmpfs /run --dir /run/lab --tmpfs /home --tmpfs /mnt --ro-bind "$T" /mnt/lab --bind "$OUT" /mnt/out --ro-bind /home/omarchy/Projects/eyelinux/summit/cutout/lab/cage/usr /mnt/cage --ro-bind /home/omarchy/Projects/eyelinux/summit/cutout/lab/cage-test /mnt/cage-test --chdir /tmp --setenv BIN "${BIN:-}" --setenv WRAP "${WRAP:-}" --setenv GUARD $GUARD --setenv GRABS $GRABS bash /mnt/out/inner.sh > "$OUT/result.jsonl" 2> "$OUT/stderr.txt"
cat "$OUT/result.jsonl"; cat "$OUT/stderr.txt" | head -5; echo "child score $(cat "$OUT/child_score" 2>/dev/null) preload lines $(cat "$OUT/child_preload" 2>/dev/null)"
