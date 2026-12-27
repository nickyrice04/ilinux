#!/usr/bin/env python3
"""Compile & SPIR-V validate all Neon Vulkan compute shaders and build neon_sparse_decode.so.
Keeps all outputs strictly inside neon/build/ without touching Astra's pinned artifacts.
"""
from pathlib import Path
import hashlib, json, os, struct, subprocess as sp, sys, tempfile

HERE = Path(__file__).resolve().parent
BUILD = HERE / 'build'
TREE = Path('/home/omarchy/eyelinux')
MLX = TREE / 'build/night/qvk/lib/python3.14/site-packages/mlx'
NB_OBJ = TREE / 'build/night/q8/nb.o'
NANOBIND = TREE / 'build/night/q8/dep/nanobind'
VK_INC = TREE / 'build/match/submit/vulkan/include'

def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()

def compile_spv(src: Path, dst: Path, defines=()):
    cmd = ['/usr/bin/glslangValidator', '-V', '--quiet', '--target-env', 'vulkan1.2']
    for d in defines:
        cmd.append(f'-D{d}')
    cmd += ['-S', 'comp', '-o', str(dst), str(src)]
    sp.run(cmd, check=True, timeout=60)
    sp.run(['/usr/bin/spirv-val', '--target-env', 'vulkan1.2', str(dst)], check=True, timeout=60)
    return dst

def validate_all_shaders():
    BUILD.mkdir(mode=0o700, exist_ok=True)
    specs = [
        ('sparse_decode_part.spv', HERE / 'sparse_decode_part.comp', ('SPLITS=16',)),
        ('sparse_decode_merge.spv', HERE / 'sparse_decode_merge.comp', ('SPLITS=16',)),
        ('attn8_opt_map.spv', HERE / 'attn8_opt_map.comp', ()),
        ('attn8_opt_norm.spv', HERE / 'attn8_opt_norm.comp', ()),
        ('lm_head_sub32_b2.spv', HERE / 'lm_head_sub32.comp', ('THREADS=128', 'BATCH=2', 'COLS=2')),
        ('lm_head_sub32_b4.spv', HERE / 'lm_head_sub32.comp', ('THREADS=128', 'BATCH=4', 'COLS=2')),
        ('fused_q8_coopmat.spv', HERE / 'fused_q8_coopmat.comp', ()),
        ('grouped_v2_2048_t8.spv', HERE / 'grouped_v2.comp', ('K=2048', 'T=8', 'MODE=1')),
        ('grouped_v2_512_t8.spv', HERE / 'grouped_v2.comp', ('K=512', 'T=8', 'MODE=1')),
    ]
    hashes = {}
    for out_name, src, defs in specs:
        dst = BUILD / out_name
        compile_spv(src, dst, defs)
        hashes[out_name] = sha(dst)
        print(f'  [OK] {out_name} ({dst.stat().st_size} B, sha256={hashes[out_name][:12]})')
    return hashes

def build_sparse_decode_so():
    part_spv = BUILD / 'sparse_decode_part.spv'
    merge_spv = BUILD / 'sparse_decode_merge.spv'
    if not (part_spv.exists() and merge_spv.exists()):
        validate_all_shaders()

    header = BUILD / 'sparse_decode.h'
    lines = ['switch (pass) {']
    for idx, (tag, spv) in enumerate([('neon_sdec_part', part_spv), ('neon_sdec_merge', merge_spv)]):
        words = ','.join(hex(w) for (w,) in struct.iter_unpack('<I', spv.read_bytes()))
        lines.append(f'case {idx}: {{ static constexpr uint32_t data[] = {{{words}}}; '
                     f'return {{"{tag}_{sha(spv)[:16]}", std::span<const uint32_t>(data)}}; }}')
    lines.append('}\n')
    header.write_text('\n'.join(lines))

    # Locate nanobind include directory (matches Astra's selector-build.py)
    nb_inc_candidates = [NANOBIND / 'include', TREE / 'build/match/nanobind/include']
    nb_inc = next((p for p in nb_inc_candidates if p.is_dir()), None)
    if nb_inc is None:
        # Fallback: ask selector-build.py where nanobind lives
        sys.path.insert(0, str(HERE.parent / 'parity/src'))
        import importlib
        sb = importlib.import_module('selector-build')
        nb_inc = sb.nan / 'include'
        robin_inc = sb.nan / 'ext/robin_map/include'
    else:
        robin_inc = nb_inc.parent / 'ext/robin_map/include'

    obj = BUILD / 'sparse_decode.o'
    so = BUILD / 'neon_sparse_decode.so'
    flags = [
        '-std=c++20', '-fPIC', '-O2', '-DNDEBUG',
        '-ffunction-sections', '-fdata-sections',
        '-fvisibility=hidden', '-fno-strict-aliasing',
        '-fvisibility-inlines-hidden', '-DNB_DOMAIN=mlx',
    ]
    inc = [f'-I{p}' for p in (
        '/usr/include/python3.14', nb_inc, robin_inc, MLX / 'include', VK_INC, BUILD
    )]
    sp.run(['/usr/bin/g++', *flags, *inc, '-c', str(HERE / 'sparse_decode.cpp'), '-o', str(obj)], check=True, timeout=90)
    sp.run([
        '/usr/bin/g++', '-shared', '-fPIC', '-Wl,--gc-sections', '-Wl,-z,relro,-z,now',
        f'-Wl,-rpath,{MLX / "lib"}', '-o', str(so), str(obj), str(NB_OBJ),
        f'-L{MLX / "lib"}', '-lmlx',
    ], check=True, timeout=90)
    print(f'  [OK] Built {so} ({so.stat().st_size} B, sha256={sha(so)[:12]})')
    return so

def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'shaders'
    hashes = validate_all_shaders()
    rec = {'shaders': hashes}
    if mode == 'all':
        so = build_sparse_decode_so()
        rec['sparse_decode_so'] = sha(so)
    (BUILD / 'manifest.json').write_text(json.dumps(rec, indent=2) + '\n')

if __name__ == '__main__':
    os.umask(0o077)
    main()
