#!/bin/bash
# SPDX-License-Identifier: MIT
# Read-only inventory of the browser graphics stack from packaging and system
# files only: never runs Chromium, never reads a user file, profile or the user's
# flags file, records no device addresses, serials or numeric hardware IDs.
# Usage: inventory.sh > chromium-inventory.txt
set -uo pipefail
export LC_ALL=C
q() { pacman -Q "$1" 2>/dev/null || echo "$1 not installed"; }
qi() { pacman -Qi "$1" 2>/dev/null | grep -E '^(Name|Version|Architecture|Packager|Build Date|Install Date|Install Reason|Description|URL) ' | sed 's/  */ /g'; }
sec() { printf '\n## %s\n' "$1"; }
echo "# webapps inventory (packaging and system files only)"
echo "kernel $(uname -r)  arch $(uname -m)  page size $(getconf PAGESIZE)"
sec "Chromium package"
qi chromium
echo "owner of /usr/bin/chromium: $(pacman -Qoq /usr/bin/chromium 2>/dev/null)"
echo "/usr/bin/chromium: $(file -b /usr/bin/chromium | cut -d, -f1-2)"
echo "launcher reads: $(grep -aoE '(/etc/chromium-flags\.conf|chromium-flags\.conf|CHROMIUM_USER_FLAGS|CHROMIUM_FLAGS)' /usr/bin/chromium | sort -u | tr '\n' ' ')"
echo "/etc/chromium-flags.conf: $([ -e /etc/chromium-flags.conf ] && echo present || echo absent)"
echo "chrome-sandbox: $(stat -c '%A %U' /usr/lib/chromium/chrome-sandbox)"
echo "files in /usr/lib/chromium: $(cd /usr/lib/chromium && ls | grep -vE '^(locales|resources)$' | tr '\n' ' ')"
sec "ELF LOAD alignment (16K pages need >= 0x4000)"
for f in /usr/lib/chromium/chromium /usr/lib/chromium/chrome_crashpad_handler /usr/lib/chromium/chrome-sandbox \
	/usr/lib/chromium/libEGL.so /usr/lib/chromium/libGLESv2.so /usr/lib/chromium/libvk_swiftshader.so \
	/usr/lib/chromium/libvulkan.so.1 /usr/lib/chromium/libqt6_shim.so /usr/lib/libgallium-*.so /usr/lib/libvulkan_asahi.so \
	/usr/lib/libEGL_mesa.so.0 /usr/lib/libva.so.2 /usr/lib/libdav1d.so.7 /usr/lib/libvpx.so.? /usr/lib/libaom.so.3; do
	[ -e "$f" ] || continue
	al=$(readelf -lW "$f" 2>/dev/null | awk '$1 == "LOAD" {print $NF}' | sort -u | tr '\n' ' ')
	echo "$(basename "$f"): $al"
done
sec "Managed Chromium policies (/etc/chromium/policies/managed)"
for f in /etc/chromium/policies/managed/*.json; do
	[ -e "$f" ] || continue
	echo "$(basename "$f") [$(pacman -Qoq "$f" 2>/dev/null || echo 'no package')]: $(tr -d '\n' <"$f" | tr -s ' ')"
done
sec "Omarchy defaults"
q omarchy-dev; q omarchy-settings-dev
f=/usr/share/omarchy/config/chromium-flags.conf
echo "$f [$(pacman -Qoq $f 2>/dev/null)]; same as /etc/skel copy: $(cmp -s $f /etc/skel/.config/chromium-flags.conf && echo yes || echo no)"
sed 's/^/  /' "$f"
for b in omarchy-launch-webapp omarchy-cmd-browser-handoff omarchy-webapp-install omarchy-webapp-remove omarchy-webapp-remove-all omarchy-launch-browser; do
	p=$(command -v "$b") && echo "$b: $p [$(pacman -Qoq "$p" 2>/dev/null)] sha256 $(sha256sum "$p" | cut -c1-16)"
done
sec "Graphics and media packages"
for p in mesa-aurora vulkan-aurora libglvnd vulkan-icd-loader libva libvdpau ffmpeg dav1d libvpx aom openh264 \
	bubblewrap hyprland xorg-xwayland vulkan-tools mesa-utils libva-utils; do q "$p"; done
sec "Mesa, VA-API and Vulkan drivers (file names only)"
echo "DRI: $(cd /usr/lib/dri 2>/dev/null && ls *_dri.so 2>/dev/null | sed 's/_dri\.so//' | tr '\n' ' ')"
echo "VA-API: $(cd /usr/lib/dri 2>/dev/null && ls *_drv_video.so 2>/dev/null | sed 's/_drv_video\.so//' | tr '\n' ' ')"
for j in /usr/share/vulkan/icd.d/*.json; do echo "Vulkan ICD $(basename "$j"): $(grep -o '"library_path"[^,}]*' "$j")"; done
for j in /usr/share/vulkan/implicit_layer.d/*.json; do echo "Vulkan implicit layer $(basename "$j")"; done
for j in /usr/share/glvnd/egl_vendor.d/*.json; do echo "EGL vendor $(basename "$j"): $(grep -o '"library_path"[^,}]*' "$j")"; done
sec "DRM nodes (driver names only)"
for n in /sys/class/drm/card[0-9] /sys/class/drm/renderD*; do
	[ -e "$n/device/driver" ] && echo "$(basename "$n"): $(basename "$(readlink "$n/device/driver")") $(stat -c '%A %G' /dev/dri/$(basename "$n"))"
done
sec "Video decode hardware nodes"
echo "V4L2 decoders visible: $(ls /sys/class/video4linux 2>/dev/null | wc -l) video4linux nodes (names not recorded)"
