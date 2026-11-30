#!/bin/bash
# SPDX-License-Identifier: MIT
# Runs as a test-only systemd service in the no-disk, no-network guest.
set -euo pipefail
trap 'rc=$?; if [ "$rc" != 0 ]; then echo ILINUX31AZ_VZ_SMOKE_FAILED; fi; systemctl --no-block poweroff' EXIT
test "$(cat /proc/1/comm)" = systemd
test "$(uname -r)" = 7.3.0-j716c-bringup-unified
test "$(getconf PAGESIZE)" = 16384
test "$(getconf _NPROCESSORS_ONLN)" = 8
test "$(ls /sys/class/net)" = lo
for disk in /sys/block/*; do
    case "${disk##*/}" in loop*|ram*|zram*|'*') ;; *) exit 1 ;; esac
done
printf 'kernel=%s page_size=%s virtual_cpus=%s\n' \
    "$(uname -r)" "$(getconf PAGESIZE)" "$(getconf _NPROCESSORS_ONLN)"
for module in aurora appledrm apple_centauri_t6050 apple-soc-cpufreq spi-hid-apple-of; do
    modprobe --show-depends "$module" >/dev/null
done
pacman -Q hyprland mesa-aurora vulkan-aurora vulkan-icd-loader
install -d -m 0700 -o omarchy -g "$(id -gn omarchy)" /run/ilinux-vm-smoke
omarchy_run=(runuser -u omarchy -- env XDG_RUNTIME_DIR=/run/ilinux-vm-smoke)
"${omarchy_run[@]}" Hyprland --version
# The Lua parser and the compositor's session-dependent config mode are
# different checks. Always report the latter's outcome alongside the boot.
config=/home/omarchy/.config/hypr/hyprland.lua
"${omarchy_run[@]}" luac -p "$config"
echo ILINUX31AZ_HYPRLAND_LUA_SYNTAX_PASS
cat > /run/ilinux-vm-smoke/minimal.lua <<'LUA'
hl.config({ general = { border_size = 1 } })
LUA
cat > /run/ilinux-vm-smoke/timer.lua <<'LUA'
hl.timer(function() end, { timeout = 15000, type = "oneshot" })
LUA
verify_config() {
    local name=$1 config_path=$2
    if "${omarchy_run[@]}" OMARCHY_PATH=/usr/share/omarchy HYPRLAND_INSTANCE_SIGNATURE=ilinux-vm-smoke \
            timeout 8s stdbuf -oL -eL Hyprland --verify-config -c "$config_path"; then
        printf 'ILINUX31AZ_HYPRLAND_CONFIG %s exit=0\n' "$name"
    else
        printf 'ILINUX31AZ_HYPRLAND_CONFIG %s exit=%d\n' "$name" "$?"
    fi
}
verify_config MINIMAL /run/ilinux-vm-smoke/minimal.lua
verify_config TIMER /run/ilinux-vm-smoke/timer.lua
verify_config OMARCHY "$config"
EGL_PLATFORM=surfaceless LIBGL_ALWAYS_SOFTWARE=1 python3 -I - <<'PY'
import ctypes as C

for library in ('libgbm.so.1', 'libvulkan.so.1', '/usr/lib/libvulkan_asahi.so'):
    C.CDLL(library)
egl = C.CDLL('libEGL.so.1')
egl.eglGetDisplay.argtypes = [C.c_void_p]
egl.eglGetDisplay.restype = C.c_void_p
egl.eglInitialize.argtypes = [C.c_void_p, C.POINTER(C.c_int), C.POINTER(C.c_int)]
egl.eglTerminate.argtypes = [C.c_void_p]
display = egl.eglGetDisplay(None)
major, minor = C.c_int(), C.c_int()
if not display or not egl.eglInitialize(display, C.byref(major), C.byref(minor)):
    raise RuntimeError('Surfaceless Mesa EGL initialization failed')
print(f'VM software EGL {major.value}.{minor.value}')
if not egl.eglTerminate(display):
    raise RuntimeError('EGL display teardown failed')
PY
echo ILINUX31AZ_VZ_SMOKE_PASS
