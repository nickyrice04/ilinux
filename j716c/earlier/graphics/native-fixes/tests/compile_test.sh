#!/bin/bash
# compile_test.sh [DEADLINE_EPOCH]
#
# Compiles the installed d1c183b2c39 agx_pipe.c and agx_query.c, original and patched, with the include
# directories and C flags of the asahi gallium driver build, in a private tmpfs directory, at nice 19 on CPU 0,
# with a 2 GiB address-space cap, without meson and without writing anything under dist/. EXPERIMENTAL.
#
# Generated headers come from d1c's own generators (agx_pack.h, NIR, builtin_types.h, u_format_gen.h; mako from
# dist/build/deps). libagx_shaders.h (asahi_clc), libagx.h (vtn_bindgen2) and libpoly.h are made from the
# libagx/libpoly SPIR-V; no d1c build of those tools exists here, so stage 1 uses the 27.0.0-devel copies in
# dist/build/out as stand-ins and compares orig with patched diagnostic by diagnostic. Stage 2, if time is left,
# runs the 27.0.0-devel mesa_clc, vtn_bindgen2 and asahi_clc on the d1c kernels and compiles again.
# Every step stops at DEADLINE_EPOCH (default 09:59:30 today).
set -u
nf=$(cd "$(dirname "$0")/.." && pwd)
gfx=$(cd "$nf/.." && pwd)
mesa=$gfx/dist/mesa
bld=$gfx/dist/build
rev=d1c183b2c39
deadline=${1:-$(date -d 'today 09:59:30' +%s)}
work=$(mktemp -d "${XDG_RUNTIME_DIR:-/run/user/$(id -u)}/nf-compile.XXXXXX")
keep() { # trimmed logs into native-fixes/tests/compile-logs, then drop the tmpfs work dir
   mkdir -p "$nf/tests/compile-logs"
   for e in "$work"/log/*.err "$work"/log/*.delta; do
      [ -e "$e" ] && head -n 400 "$e" | sed "s|$work/src/||g; s|$work/||g" >"$nf/tests/compile-logs/${e##*/}"
   done
   du -sh "$work" | sed "s|$work|private tmpfs work dir|"
   rm -rf "$work"
}
trap keep EXIT
trap 'exit 143' TERM INT
ulimit -v 2097152
export PYTHONPATH=$bld/deps/python-mako/usr/lib/python3.14/site-packages:$bld/deps/python-markupsafe/usr/lib/python3.14/site-packages
src=$work/src S=$work/src/src gen=$work/gen sb=$work/standin f2=$work/stage2
mkdir -p "$src" "$gen/src/asahi/genxml" "$gen/src/compiler/nir" "$gen/src/util/format" "$sb" "$f2" "$work/obj" \
   "$work/log"
exec 3>&1

left() { echo $((deadline - $(date +%s))); }
# run NAME STDOUT|- CMD...: one step, niced, on CPU 0, cut at the deadline; stderr kept in log/NAME.err
run() {
   local name=$1 out=$2 t s rc
   shift 2
   t=$(left)
   if [ "$t" -lt 3 ]; then
      echo "SKIP $name: deadline" >&3
      return 124
   fi
   [ "$out" = - ] && out=$work/log/$name.out
   s=$(date +%s%N)
   timeout -k 1 "$t" nice -n 19 taskset -c 0 "$@" >"$out" 2>"$work/log/$name.err"
   rc=$?
   printf '%-34s rc %3d %7d ms\n' "$name" "$rc" $((($(date +%s%N) - s) / 1000000)) >&3
   [ "$rc" -ne 0 ] && tail -n 3 "$work/log/$name.err" | cut -c1-220 | sed 's/^/    /' >&3
   return "$rc"
}

echo "== d1c sources and generated headers ($(date +%T))"
run archive - sh -c "git -C '$mesa' archive $rev src/asahi src/compiler src/gallium/auxiliary src/gallium/include \
   src/gallium/drivers/asahi src/util src/c11 src/virtio src/poly include | tar -x -C '$src'" || exit 1
D=$S/gallium/drivers/asahi
for f in agx_pipe agx_query; do
   cmp -s "$D/$f.c" "$nf/orig-d1c/$f.c" && echo "$f.c: orig-d1c copy matches $rev" || echo "$f.c: orig-d1c copy DIFFERS"
   cp "$nf/patched/$f.c" "$D/$f.patched.c"
done
run gen_pack "$gen/src/asahi/genxml/agx_pack.h" python3 "$S/asahi/genxml/gen_pack.py" \
   "$S/asahi/genxml/cmdbuf.xml" "$S/asahi/genxml/agx_pack_header.h"
run nir_opcodes_h "$gen/src/compiler/nir/nir_opcodes.h" python3 "$S/compiler/nir/nir_opcodes_h.py"
run nir_builder_opcodes_h "$gen/src/compiler/nir/nir_builder_opcodes.h" python3 "$S/compiler/nir/nir_builder_opcodes_h.py"
run nir_intrinsics_h - python3 "$S/compiler/nir/nir_intrinsics_h.py" --out "$gen/src/compiler/nir/nir_intrinsics.h"
run nir_intrinsics_indices_h - python3 "$S/compiler/nir/nir_intrinsics_indices_h.py" \
   --out "$gen/src/compiler/nir/nir_intrinsics_indices.h"
run builtin_types_h - python3 "$S/compiler/builtin_types_h.py" "$gen/src/compiler/builtin_types.h"
run u_format_gen_h "$gen/src/util/format/u_format_gen.h" python3 "$S/util/format/u_format_table.py" \
   "$S/util/format/u_format.yaml" --enums
run shader_stats_h "$gen/src/util/shader_stats.h" python3 "$S/util/process_shader_stats.py" \
   "$S/util/shader_stats.rnc" "$S/util/shader_stats.xml"
cp "$bld/out/src/aurora/lib/libagx_shaders.h" "$bld/out/src/aurora/libagx/libagx.h" "$bld/out/src/poly/cl/libpoly.h" "$sb/"

# C flags of the real build (configure results of this machine), from the 27.0.0-devel compile database
python3 -I - "$bld/out/compile_commands.json" >"$work/flags" <<'EOF'
import json, shlex, sys
cc = json.load(open(sys.argv[1]))
e = next(e for e in cc if e['file'].endswith('/aurora/lib/agx3_cdm_decode_core.c'))
for t in shlex.split(e['command'])[1:]:
    if t.startswith(('-D', '-W', '-std=')) or (t.startswith('-f') and not t.startswith('-fdiagnostics')):
        print(t.replace('27.0.0-devel', '26.3.0-devel').replace('"27.0.0"', '"26.3.0"'))
EOF
mapfile -t F <"$work/flags"
echo "flags: ${#F[@]} from the build database, plus -Wno-c2x-extensions (libasahi c_args)"

inc() { # include directories of libasahi and its dependencies, generated dirs after their sources
   echo "-I$D -I$S/gallium/auxiliary -I$S/gallium/include -I$src/include -I$S -I$gen/src"
   echo "-I$S/asahi -I$S/asahi/layout -I$S/asahi/lib -I$S/asahi/genxml -I$gen/src/asahi/genxml -I$S/asahi/compiler"
   echo "-I$S/virtio/virtio-gpu -I$S/virtio/vdrm"
   echo "-I$S/compiler/nir -I$gen/src/compiler/nir -I$S/compiler -I$gen/src/compiler"
   echo "-I$S/util -I$gen/src/util -I$S/util/format -I$gen/src/util/format -I$S/asahi/libagx -I$S/poly/cl"
   echo "-I/usr/include/libdrm $*"
}

# compile STAGE EXTRA_INCLUDES: four objects; diagnostics in log/
compile() {
   local stage=$1 f v file
   shift
   for f in agx_pipe agx_query; do
      for v in orig patched; do
         file=$D/$f.c
         [ "$v" = patched ] && file=$D/$f.patched.c
         # shellcheck disable=SC2046
         run "$stage-$f-$v" - cc "${F[@]}" -Wno-c2x-extensions -U_FORTIFY_SOURCE -fdiagnostics-color=never -fmax-errors=0 ${OPT:--O0} \
            $(inc "$@") -c "$file" -o "$work/obj/$stage-$f-$v.o"
      done
   done
}

# compare STAGE: diagnostics of patched against orig, line numbers dropped; any diagnostic on a changed line
compare() {
   local stage=$1 f o p
   for f in agx_pipe agx_query; do
      o=$work/log/$stage-$f-orig.err p=$work/log/$stage-$f-patched.err
      printf '%s %s: orig %d errors %d warnings, object %s | patched %d errors %d warnings, object %s\n' \
         "$stage" "$f" "$(grep -c ': error:' "$o")" "$(grep -c ': warning:' "$o")" \
         "$([ -s "$work/obj/$stage-$f-orig.o" ] && echo yes || echo no)" \
         "$(grep -c ': error:' "$p")" "$(grep -c ': warning:' "$p")" \
         "$([ -s "$work/obj/$stage-$f-patched.o" ] && echo yes || echo no)"
      diff <(grep -E ': (error|warning):' "$o" | sed -E 's/:[0-9]+:[0-9]+:/:/' | sort) \
         <(grep -E ': (error|warning):' "$p" | sed -E 's/\.patched\.c/.c/; s/:[0-9]+:[0-9]+:/:/' | sort) \
         >"$work/log/$stage-$f.delta"
      echo "  diagnostics only in patched: $(grep -c '^>' "$work/log/$stage-$f.delta"), only in orig: $(grep -c '^<' "$work/log/$stage-$f.delta")"
      grep '^[<>]' "$work/log/$stage-$f.delta" | head -n 8 | cut -c1-220 | sed 's/^/    /'
      # lines added by the patch, and any diagnostic that points at them
      diff --unchanged-line-format= --old-line-format= --new-line-format='%dn
' "$D/$f.c" "$D/$f.patched.c" >"$work/log/$f.added"
      local hits=0 n
      while read -r n; do
         grep -E "$f\.patched\.c:$n:[0-9]+: (error|warning)" "$p" | cut -c1-220 | sed 's/^/    ON NEW LINE: /'
         hits=$((hits + $(grep -cE "$f\.patched\.c:$n:[0-9]+: (error|warning)" "$p")))
      done <"$work/log/$f.added"
      echo "  added lines: $(wc -l <"$work/log/$f.added"), diagnostics on them: $hits"
      echo "  first orig diagnostics:"
      grep -E ': (error|warning):' "$o" | head -n 6 | sed -E "s|$work/src/||" | cut -c1-200 | sed 's/^/    /'
   done
}

echo "== stage 1: d1c headers, 27.0.0-devel libagx_shaders.h, libagx.h, libpoly.h stand-ins ($(date +%T))"
compile s1 "-I$sb"
compare s1

echo "== stage 2: d1c libagx kernels through the 27.0.0-devel mesa_clc, vtn_bindgen2, asahi_clc ($(date +%T))"
if [ "$(left)" -lt 60 ]; then
   echo "not started: $(left) s left"
   exit 0
fi
export LD_LIBRARY_PATH=$bld/toolchain/usr/lib:$bld/deps/spirv-llvm-translator/usr/lib
L=$S/asahi/libagx
run mesa_clc - "$bld/out/src/compiler/clc/mesa_clc" -o "$f2/libagx.spv" \
   "$L/compression.cl" "$L/copy.cl" "$L/as_properties.cl" "$L/draws.cl" "$L/geometry.cl" "$L/query.cl" \
   "$L/tessellation.cl" "$L/tessellator.cl" "$L/texture.cl" "$L/helper.cl" -- \
   "-I$src/include" "-I$S/compiler/libcl" "-I$S/poly/cl" "-I$L" "-I$S" "-I$S/asahi" "-I$L/shaders" \
   "-I$gen/src/asahi/genxml" -cl-std=cl2.0 -D__OPENCL_VERSION__=200 -DHAVE___BUILTIN_FFS -DHAVE___BUILTIN_CLZ \
   -DNDEBUG &&
   run vtn_bindgen2 - "$bld/out/src/compiler/spirv/vtn_bindgen2" "$f2/libagx.spv" "$f2/libagx.cpp" "$f2/libagx.h" &&
   run asahi_clc - "$bld/out/src/aurora/clc/asahi_clc" "$f2/libagx.spv" "$f2/libagx_shaders.h" "$f2/libagx_shaders.c" &&
   {
      compile s2 "-I$f2 -I$sb"
      compare s2
   }
echo "== end $(date +%T)"
