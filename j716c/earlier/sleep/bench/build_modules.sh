#!/bin/bash
# Build kmod/eyepmwd and kmod/pmhang against the QEMU test kernel (loadable in
# the bench) and against the build 58 configuration (compile test only: that
# tree has no vmlinux, so modpost cannot resolve symbols; instead every
# undefined symbol is checked against the exports of the running kernel,
# which /proc/kallsyms lists as __ksymtab_<name> even without root).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
S=$(dirname "$here")
export ARCH=arm64 PATH=$S/build/tools/bin:$PATH
"$here/guard.sh" >/dev/null
rc=0
for k in kvirt k58; do
  [[ -f $S/build/$k/.config ]] || { echo "skip $k: not configured"; continue; }
  for m in eyepmwd pmhang; do
    out=$S/build/mod-$k/$m
    mkdir -p "$out"
    extra=()
    [[ $k == k58 ]] && extra=(KBUILD_MODPOST_WARN=1)
    if ! nice -n 19 make -s -C "$S/build/$k" M="$S/kmod/$m" MO="$out" -j3 W=1 "${extra[@]}" modules \
         > "$out/build.log" 2>&1; then
      echo "FAIL $k/$m"; grep -E 'error|warning' "$out/build.log" | head -20; rc=1; continue
    fi
    if grep -E '(error|warning):' "$out/build.log" | grep -v 'Module.symvers' >/dev/null; then
      echo "WARN $k/$m"; grep -E '(error|warning):' "$out/build.log" | head -10; rc=1
    fi
    if [[ $k == k58 && $(uname -r) == 7.3.0-1-58-ARCH ]]; then
      missing=$(nm -u "$out/$m.ko" | awk '{print $2}' | while read -r s; do
        grep -q " __ksymtab_$s\$" /proc/kallsyms || echo "$s"; done)
      if [[ -n $missing ]]; then echo "UNEXPORTED in running kernel ($m): $missing"; rc=1
      else echo "ok $k/$m: all $(nm -u "$out/$m.ko" | wc -l) imports exported by the running kernel"; fi
    else
      echo "ok $k/$m: $(stat -c %s "$out/$m.ko") bytes"
    fi
  done
done
exit $rc
