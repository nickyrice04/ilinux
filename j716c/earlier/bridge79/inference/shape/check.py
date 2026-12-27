#!/usr/bin/python3 -IB
"""Build the fixed packed math scene and exercise it with software Vulkan only."""
import hashlib
import json
import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE.parent))
import bindings as b
from bindings import need
from shape import limits

HEADERS = b.ROOT/'parity/bin/borealis/deps/vulkan-headers/usr/include'
LVP = b.ROOT/'parity/bin/recent/bin/sys/vulkan-lavapipe-aurora/usr/lib/libvulkan_lvp.so'
LVP_SHA = '06d4d6a922591577b772d1f35e860d33d1fe9d2b74a80c6fc37231ec0a78e430'
SPIRV = '2621ee36aaade23e8edae6c7ead61bf124fd6f6febe12e433e504b4d3c263f08'
BINARY = '8391037587d4e239c31f7fb998bcd82b4f155a67a43e4fba58b67d07a7cdd326'
SOURCES = {
    'runner.c': 'b9b6471ed419095babc11e14592142a2075354cca4d38a58384767c6f76d86ec',
    'reference.h': '44390a925846ead10583e16f86497c99f274eaa014310be2d2efa3828466f5b1',
    'qwen_packed.comp': 'a6346d412a89d5849db8738cecc6a38fa89eea7f63c98310468aceb31ebabf9e',
}
TOOLS = {
    'glslangValidator': '529bd0780aca599eba0a0217d8c8256a7848e8fb40c079e68bb7ecd055d98f57',
    'spirv-val': 'cf4b94cff645b87fb9a518d88ce8d853677edd05d50fad6ba765317c568db2ea',
    'bwrap': '18b6ad78d8144efa4ef5a215782ada633c6263a110c37e2fbe9a888b9cb591be',
    'gcc': '741ced8152a820a28ab88603dd1ceb2343245728ac784839e4b5390f2411890e',
}
SHAPE = dict(scene='qwen_packed', experts=37, width=256, dot_products=111)
GOOD = dict(**SHAPE, ok=148, bad=0, hash='c3ac503c9cd67c2a')
MUTATIONS = {
    'wrong_group': ('i/128u', 'i/64u'),
    'wrong_nibble': ('(i/32u & 1u)*4u', '(i/32u & 1u)*0u'),
    'wrong_expert': ('13u + 5u', '13u + 6u'),
}


def restrict():
    os.umask(0o077)
    os.sched_setaffinity(0, {min(os.sched_getaffinity(0))})
    os.nice(19)
    limits.files()


def sources():
    for tool, digest in TOOLS.items():
        b.system('/usr/bin/'+tool, digest, 'tool_'+tool)
    for header, digest in [
        ('vulkan_core.h', '2f64fd6c7c3f342b0e44f039f1c359b7f0e6cfcb71a7dca1cc5156282faa3b51'),
        ('vk_platform.h', 'a2cd9085c66776845d2524c3b0e73ccf4827ba046aa6f676c4b8ddbed47d6552')]:
        b.pinned(HEADERS/'vulkan'/header, digest, 'vulkan_headers')
    return {k: b.pinned(HERE/k, digest, 'scene_source', data=True) for k, digest in SOURCES.items()}


def command(folder, argv, expected=0):
    env = dict(PATH='/usr/bin', LANG='C', TMPDIR=str(folder), HOME=str(folder))
    # These are CPU-only compiler tools and the optional software control.
    # Logs are capped while written and again on read. Keep the out-of-process
    # loader's virtual reservations separate from the tiny GPU program.
    def restrict_child():
        limits.files()
        limits.cap(resource.RLIMIT_AS, 1536*limits.MIB)
        limits.cap(resource.RLIMIT_CPU,8)

    with tempfile.TemporaryFile(dir=folder) as out:
        job=subprocess.Popen(argv, env=env, cwd=folder, stdin=subprocess.DEVNULL, stdout=out,
                             stderr=subprocess.DEVNULL, start_new_session=True, preexec_fn=restrict_child)
        try:
            rc=job.wait(timeout=8)
        finally:
            if job.poll() is None:
                try:
                    os.killpg(job.pid,9)
                except ProcessLookupError:
                    pass
                job.wait(timeout=1)
        need(rc==expected,'unexpected_exit')
        out.seek(0)
        data=out.read(65537)
        need(len(data)<=65536,'tool_output_limit')
        return data


def product(path,limit):
    # All generated files live in the new private build directory.
    with path.open('rb') as f:
        data=f.read(limit+1)
    need(0 < len(data) <= limit,'artifact_size')
    return data


def build(folder, fault=''):
    code = sources()
    glsl = code['qwen_packed.comp'].decode()
    if fault:
        old, new = MUTATIONS[fault]
        need(glsl.count(old) == 1, 'mutation_target')
        glsl = glsl.replace(old, new)
    (folder/'packed.comp').write_text(glsl)
    command(folder, ['glslangValidator', '-V', '--target-env', 'vulkan1.3', '-o', 'packed.spv', 'packed.comp'])
    command(folder, ['spirv-val', '--target-env', 'vulkan1.3', 'packed.spv'])
    module = product(folder/'packed.spv',256*1024)
    need((hashlib.sha256(module).hexdigest() == SPIRV) == (not fault), 'spirv')
    words = ','.join(hex(x) for x, in struct.iter_unpack('<I', module))
    (folder/'packed.h').write_text('static const uint32_t spirv[] = {'+words+'};\n')
    for filename in ('reference.h', 'runner.c'):
        (folder/filename).write_bytes(code[filename])
    command(folder, ['gcc', '-std=gnu11', '-O2', '-Wall', '-Wextra', '-Werror',
                     '-I', str(HEADERS), '-I.', 'runner.c', '-o', 'check', '-l:libvulkan.so.1',
                     '-ldl', '-Wl,--build-id=none', '-s'])
    (folder/'check').chmod(0o500)
    digest = hashlib.sha256(product(folder/'check',limits.MIB)).hexdigest()
    need((digest == BINARY) == (not fault), 'binary')
    return digest


def base(binary):
    return ['/usr/bin/bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--cap-drop', 'ALL',
            '--ro-bind', '/usr', '/usr', '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/bin', '/bin',
            '--proc', '/proc', *limits.small_mount('/tmp'), *limits.small_mount('/home'),
            *limits.small_mount('/run'),
            '--perms', '0700', '--dir', '/run/local', '--dir', '/tmp/home',
            '--hostname', 'local', '--chdir', '/tmp/home', '--ro-bind', str(binary), '/lab/check']


def software(folder, fault=''):
    # An empty /dev and /sys, no host home or GPU nodes, private /proc and network namespace.
    argv = base(folder/'check') + [
        '--size', str(limits.MIB), '--tmpfs', '/dev', *limits.small_mount('/sys'),
        '--ro-bind', str(LVP), '/lab/lvp.so',
            '--ro-bind', str(folder/'lvp.json'), '/lab/lvp.json',
            '--clearenv', '--setenv', 'PATH', '/usr/bin', '--setenv', 'HOME', '/tmp/home',
            '--setenv', 'XDG_RUNTIME_DIR', '/run/local',
            '--setenv', 'VK_DRIVER_FILES', '/lab/lvp.json', '--setenv', 'LP_NUM_THREADS', '1',
            '--setenv', 'MESA_SHADER_CACHE_DISABLE', 'true', '--', '/lab/check']
    if fault in ('flip', 'drop'):
        argv.append(fault)
    scene = json.loads(command(folder, argv, 1 if fault else 0))
    bad = {'': 0, 'flip': 1}.get(fault, 37)
    need(scene == dict(**SHAPE, engine='lavapipe', ok=148-bad, bad=bad, hash=scene['hash']), 'scene')
    need((scene['hash'] == GOOD['hash']) == (not fault), 'wrong_control')
    return dict(checks=scene['ok'], rejected=scene['bad'], hash=scene['hash'])


def check():
    restrict()
    b.pinned(LVP, LVP_SHA, 'software_driver')
    with tempfile.TemporaryDirectory(dir=HERE) as temp:
        folder = Path(temp)
        (folder/'lvp.json').write_text(json.dumps(dict(file_format_version='1.0.1',
            ICD=dict(library_path='/lab/lvp.so', library_arch='64', api_version='1.4.370'))))
        digest = build(folder)
        cases = {name or 'positive': software(folder, name) for name in ('', 'flip', 'drop')}
        for fault in MUTATIONS:
            build(folder, fault)
            cases[fault] = software(folder, fault)
        return dict(schema='bridge79.inference.shape/1', cpu_only=True, authorized=False,
                    spirv_sha256=SPIRV, binary_sha256=digest, cases=cases, exit=0)


if __name__ == '__main__':
    try:
        need(len(sys.argv) == 1, 'no_arguments')
        report = check()
    except b.Mismatch as exc:
        report = dict(exit=1, reason=str(exc), authorized=False)
    except (OSError, ValueError, KeyError, subprocess.SubprocessError):
        report = dict(exit=2, reason='unavailable', authorized=False)
    print(json.dumps(report, sort_keys=True))
    raise SystemExit(report['exit'])
