#!/bin/bash
# The modprobe rule and the setup script, with stub commands and a made-up root. Loads nothing.
set -u; here=$(dirname "$(readlink -f "$0")"); W=$(mktemp -d "$here/../work/cam.XXXX"); trap 'rm -rf "$W"' EXIT; bad=0
ok() { [ "$2" = "$3" ] && echo "ok   $1" || { echo "FAIL $1: $2"; bad=1; }; }
rule=$(sed -n 's/^install apple_isp //p' "$here/eyelinux-camera-79.conf" | sed "s#/usr/bin/#$W/bin/#g; s#/usr/local/lib/#$W/root/usr/local/lib/#g"); mkdir -p "$W/bin"
printf '#!/bin/bash\necho "modprobe $*" >> %s/log\n' "$W" > "$W/bin/modprobe"; printf '#!/bin/bash\necho "insmod $*" >> %s/log; [ ! -e %s/broken ]\n' "$W" "$W" > "$W/bin/insmod"
go() { printf '#!/bin/bash\necho %s\n' "$1" > "$W/bin/uname"; chmod +x "$W"/bin/*; : > "$W/log"; CMDLINE_OPTS="" sh -c "$rule"; cut -d' ' -f1,2 "$W/log" | sed 's# .*/# #' | tr '\n' ','; }
export CAMERA_ROOT=$W/root; mkdir -p "$W/root"
ok "58, nothing installed" "$(go 7.3.0-1-58-ARCH)" "modprobe --ignore-install,"
"$here/setup.sh" apply >/dev/null; ok "installed" "$("$here/setup.sh" check | cut -c1-2)" ok
ok "58, installed" "$(go 7.3.0-1-58-ARCH)" "modprobe --ignore-install,"
ok "79" "$(go 7.3.0-1-79-ARCH)" "modprobe -a,insmod apple-isp.ko,"
ok "79-clk1" "$(go 7.3.0-1-79-clk1-ARCH)" "modprobe --ignore-install,"
: > "$W/broken"; ok "79, file does not load" "$(go 7.3.0-1-79-ARCH)" "modprobe -a,insmod apple-isp.ko,modprobe --ignore-install,"
"$here/setup.sh" undo >/dev/null; ok "undo leaves no file" "$(find "$W/root" -type f | wc -l)" 0
[ "$(sh -n -c "$(sed -n 's/^install apple_isp //p' "$here/eyelinux-camera-79.conf")" 2>&1)" = "" ] && echo "ok   valid shell"; [ $bad = 0 ]
