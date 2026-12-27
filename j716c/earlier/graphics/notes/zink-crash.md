# Dec 20 Borealis + Zink crash: root cause and fix (for an upstream report)

**Affected:** aurora-silicon/mesa 6ef90e9804 (alarm-aurora testing-20261221.5, `vulkan-aurora`
1:27.0.0_devel.202612202013.6ef90e98042-4), and by inspection `aurora-wip` 5c1919ef6b2 (2026-12-21 02:10 EST).
Not affected: the installed 26.3 d1c183b and the Dec 14 53d0ae5 Vulkan drivers.
**Hardware:** J716c, M5 Max, G17C (AGX3C), kernel 7.3.0-1-58-ARCH.

## Symptom

Blender 5.2.3, `--gpu-backend opengl` with `MESA_LOADER_DRIVER_OVERRIDE=zink`, background EEVEE render: SIGSEGV
about 3 s after start, before the first sample. It happens with Zink from both 26.3 and 27.0 on the Dec 20 Vulkan
driver, and never with 27.0 Zink on the 26.3 Vulkan driver (`runs/apps-zinkcross-20261221-010820`). It is
independent of `ZINK_DEBUG=nobgc`, `noshobj`, `sync`, `ZINK_DESCRIPTORS=lazy` and `HK_FS2CS=0`.

## Crash site

`bin/crashtrace.so` (gdb cannot attach on M5), 5 of 5 runs (`runs/apps-debug-zinkbisect-20261221-011014`):

```
CRASHTRACE signal 11 code 1 addr 0x0000000000000000 thread blender:zcfq0      (gl0 with ZINK_DEBUG=nobgc)
CRASHTRACE pc libvulkan_aurora.so+0x6c7f8c     lr libvulkan_aurora.so+0x6c7f88
```

The function at 0x6c7f00 builds an `agx_index` from a `nir_def` (value at +16, num_components at +20,
bit_size at +21; size 16/32/64 → 0/1/2, type NORMAL), returns it directly when `num_components <= 1`, and
otherwise calls `_mesa_hash_table_u64_search(b->shader->allocated_vec, key)` and loads `components[channel]` from the
result. That is `agx_extract_nir_src()` with `agx_emit_extract()` inlined (`src/aurora/compiler/agx_compile.c`
492-512 at 6ef90e9); the assertion `"missing agx_emit_collect_to"` is compiled out in release builds, so the
NULL result is dereferenced at 0x6c7f8c (`ldr x0, [x0, w2, uxtw #3]`).

## Failing shader

`AGX_MESA_DEBUG=shaders` with stdout line buffered (`CRASHTRACE_LINEBUF=1`) and `ZINK_DEBUG=nobgc`
(`runs/apps-debug-nirdump-20261221-011719/000-*/crash-shader.nir.txt`): the last shader is a 32x32x1 compute
shader (16 KiB shared memory, subgroup shuffles, bindless image stores); its preamble AIR was printed, the main
body crashed during emission. The body contains two swizzling vector moves feeding `vecN`:

```
con 32x3  %598 = @load_shared (%118 (0x0)) (base=0, access=speculatable, align_mul=1073741824, align_offset=0)
con 32    %599 = mov %598.x
con 32x2  %600 = mov %598.yz
con 64    %601 = @load_preamble (base=100)
con 32x3  %602 = vec3 %599, %600.x, %600.y
          @store_agx (%602, %601, %604) (access=writeonly|speculatable, base=1048584, format=r32_uint, sign_extend=0)
...
con 32x3  %710 = mov %708.yzw          (same pattern with a vec4)
```

`agx_emit_alu()` lowers every `nir_op_mov` with `UNOP(mov, mov)`, a scalar `agx_mov_to(b, dst, s0)` of the first
swizzled channel. For `%600` that leaves a 2-component destination that was never registered with
`agx_emit_collect_to()`, so `vec3 ... %600.x` reaches `agx_emit_extract()` with no entry in `allocated_vec`.
(The same scalar mov would also silently drop channels if nothing extracted from the result.)

## Fix

`src/patches/0001-agx-emit-swizzling-vector-movs-as-collects.patch`: for `nir_op_mov` with more than one
component, extract each swizzled source channel with `agx_extract_nir_src()` and build the destination with
`agx_emit_collect_to()`, like the `vec2/vec3/vec4` case; scalar moves are unchanged. An alternative or additional
fix is to scalarize or copy-propagate after the late pass that creates these moves (the pattern looks like
`nir_opt_load_store_vectorize` rewriting uses with `nir_channels()`), but the backend should accept valid NIR.

## Validation so far

- Private build `bin/sys/vulkan-aurora-6ef90e9-agxmov` (`src/build/mesafix.py`, GCC 16.1.1, same flags and
  libraries as the release): the configuration that always crashed, `blender:g26f20:gl-zink`, renders correctly,
  within 5/255 of the reference (`runs/apps-zinkfix-20261221-021357`).
- Pending (03:42 slot): the full Dec 20 GL stack on the patched driver, Blender Vulkan, Godot and the 64-material
  pipeline test against the unpatched release, which must stay pixel-identical.

## Suggested upstream regression test

A NIR unit test in `src/aurora/compiler/test/` that builds `v = load_shared(3x32)`, `a = mov v.x`,
`b = mov v.yz`, `c = vec3(a, b.x, b.y)`, stores `c`, and compiles for AGX3C; before the fix it aborts in
`agx_emit_extract` with assertions enabled.
