"""Immutable references from the 58 launchers and staged 79 kernel. No client imports."""
import ast
import hashlib
import json
import os
import stat
from pathlib import Path
from reviewed_mlx import ACTIVE

HOME = Path('/home/omarchy')
ROOT = HOME/'Projects/eyelinux'
PRIVATE = HOME/'.local/share/eyelinux/parity-vulkan-53d0ae50e04'
RECEIPT = HOME/'.local/share/eyelinux/parity-dsh/files.json'
LAB = HOME/'eyelinux/build/night'
GGUF = ROOT/'summit/gguf'
AI = ROOT/'summit/ai'
RELEASE = AI/'dist'/ACTIVE['name']
PRE = '1971953fbd827153efce11dfd9cb5e59ec03e26e729a28f506629a124771ee74'
PARENT = 'c9b4e833e65c3850d51fd42338e1a7d30d37e0739487a6da95b49f8f7bc2c28c'
CHILD = '1d13999bb0262e11d6408c95b3e1483e68c5211a7e2d3b30bbae2d144f7e99c4'
PREVIOUS = '7.3.0-1-58-ARCH'
TRIAL = '7.3.0-1-79-ARCH'
TOOL = 'd6e7c4ad830dbdc7939eaec54feee7e560b4eba6b817e6b1028159def535dc9f'
PLAN = ROOT/'summit/bootlab/validated'/TOOL/'plans/c82817b6f0e1-guarded.json'
PLAN_SHA = '302c604504617f14ade0b4cc27f1d749af6bf892bd4ec3472710b4aca99d7eca'
AURORA = {
    PREVIOUS: ('8542928cd6288f860dd7c30a57c659080313df5f',
               'eed343da08a4acc6654d5f33f3741385ae0f3765c2b374b95958a7bf1d05d606'),
    TRIAL: ('a77598e9b6e1deb23ac076ea0a235098fa8b0b26',
            '5e734c2c8f8796ba32ec2ba710b6557a94bbe481b3a999ef49184b3118780c1e'),
}
HOST = {
    '/usr/share/vulkan/icd.d/asahi_icd.aarch64.json': 'e9ce73e889942c1cb5875767fea8be34effd759d6a41f1767006eb0b099a1359',
    '/usr/lib/libvulkan_asahi.so': '653bd49b3b3ec715b3b09413382e500d225776ef96a0ad93193f6a2ff156db9f',
    '/usr/lib/libvulkan.so.1': 'bb66ec897125e9b07734bdc42e98732a0a4d329b389f9ab78a838bd76ecfcf32',
    '/usr/lib/libdrm.so.2': 'cd771d2c85a933b66874255b66edbf845b00519262b12d5994930ade3a56b48d',
}
BOARD = '5c6cb512d48e0ea38e2e6bf74cce0def9768d1af1c18771831a9a325fd77c108'
ICD = '4d2ec2e7a105daacf38531b669fb497c1b803abcc229fccf957176bbb5158feb'
SO = 'fb086459bd6b2ecfcab964b8c416de3559f15dfb0fbba07a3b0bf7da56a204b7'
DRIVER_CHOICE = 'a7d10d03faa9d9227ae4c623432afe4da8c691fc0b3abc8767da0b65a2b7be83'
BOOK = '71509138c00e89ca3e3247525f7f8bebeaf5f634443c146b18c72fd0430ad72e'
LAUNCHERS = {
    'dsh': ACTIVE['launcher'],
    'qwen4': ACTIVE['command'],
    'qwen4-fast': '05b8eefefaf14ff0e7fff9096b85bcef147e2513f25af1650425b1576a19e93f',
    'qwen4-read': '19fbdbee4e10967d093f4279eede6e194d7af9a24b33190e668c19262edefce4',
}
STACK = hashlib.sha256(json.dumps([TOOL, PLAN_SHA, AURORA, HOST, BOARD, ICD, SO,
                                  DRIVER_CHOICE, BOOK, LAUNCHERS, ACTIVE], sort_keys=True).encode()).hexdigest()


class Mismatch(ValueError):
    pass


def need(condition, label):
    if not condition:
        raise Mismatch(label)


def pinned(path, digest, label, *, owner=1000, mode=None, size=None, data=False, cap=2 << 20):
    """Inspect the object without opening it for I/O, then read that exact regular file."""
    path = Path(path)
    need(path.resolve(strict=True) == path and '..' not in path.parts, label)
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        st = os.fstat(fd)
        need(stat.S_ISREG(st.st_mode) and st.st_uid == owner and not st.st_mode & 0o022, label)
        if mode is not None:
            need(stat.S_IMODE(st.st_mode) == mode and st.st_nlink == 1, label)
        need(size is None or st.st_size == size, label)
        need(0 < st.st_size <= (cap if data else 48 << 20) <= 48 << 20, label)
        with open(f'/proc/self/fd/{fd}', 'rb') as f:
            payload = f.read(cap + 1) if data else None
            actual = hashlib.sha256(payload) if data else hashlib.file_digest(f, 'sha256')
        need(actual.hexdigest() == digest, label)
        before = st.st_dev, st.st_ino, st.st_ctime_ns
        st = path.lstat()
        need(before == (st.st_dev, st.st_ino, st.st_ctime_ns), label)
        return payload if data else st
    finally:
        os.close(fd)


def directory(path, mode, label):
    st = path.lstat()
    need(path.resolve(strict=True) == path and stat.S_ISDIR(st.st_mode) and
         st.st_uid == 1000 and stat.S_IMODE(st.st_mode) == mode, label)


def system(path, digest, label):
    path = Path(path)
    real = path.resolve(strict=True)
    need(real.parent == path.parent, label)
    pinned(real, digest, label, owner=0)


def drivers():
    for path, digest in HOST.items():
        system(path, digest, 'host_libraries')
    directory(PRIVATE, 0o700, 'private_directory')
    pinned(PRIVATE/'asahi.json', ICD, 'private_index', mode=0o400, size=212)
    pinned(PRIVATE/'libvulkan_asahi.so', SO, 'private_driver', mode=0o400)
    pinned(ROOT/'qwen/driver_choice.py', DRIVER_CHOICE, 'driver_policy')


def assignments(code, name):
    # Read literal dictionaries only after the entire launcher matched its reviewed SHA.
    return [ast.literal_eval(node.value) for node in ast.walk(ast.parse(code))
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id == name]


def launch(name):
    return pinned(HOME/'.local/bin'/('eyelinux-' + name), LAUNCHERS[name],
                  'launcher_' + name, mode=0o500, data=True)


def activation():
    """Reproduce the paired switch receipts without running any release code."""
    def digest(value):
        return hashlib.sha256((json.dumps(value, indent=2)+'\n').encode()).hexdigest()
    try:
        (AI/'switch-pending').lstat()
    except FileNotFoundError:
        pass
    else:
        raise Mismatch('mlx_switch_pending')
    local = ROOT/'parity/reports/local'
    table = json.loads(pinned(AI/'baseline/dsh.json', PRE, 'mlx_baseline', data=True, mode=0o400))
    need(table['bin/eyelinux-dsh'] == dict(sha256=PARENT, mode=0o500), 'mlx_baseline')
    table['bin/eyelinux-dsh']['sha256'] = ACTIVE['launcher']
    cli = {'bin/eyelinux-qwen4': dict(sha256=ACTIVE['command'], mode=0o500)}
    record = dict(name=ACTIVE['name'], meta=ACTIVE['meta'], desktop=True,
                  command=ACTIVE['command'], launcher=ACTIVE['launcher'], receipt=digest(table))
    pinned(local/'dsh.json', digest(table), 'dsh_deployment', mode=0o600)
    pinned(local/'qwen4.json', digest(cli), 'mlx_deployment', mode=0o600)
    pinned(AI/'activation/record.json', digest(record), 'activation_record', mode=0o400)
    pinned(AI/'activation/eyelinux-dsh', ACTIVE['launcher'], 'activation_launcher', mode=0o400)
    pinned(RELEASE/'release.json', ACTIVE['meta'], 'mlx_release_manifest', mode=0o400)


def mlx():
    activation()
    first, second = launch('dsh'), launch('qwen4')
    for name in ('PIN', 'EXTRA'):
        a = assignments(first, name)
        need(len(a) == 1 and a == assignments(second, name), 'mlx_receipt_pair')
    need(assignments(first, 'PIN') == [BOOK], 'mlx_receipt')
    directory(RELEASE, 0o500, 'mlx_release')
    extensions, = assignments(first, 'EXTRA')
    need(len(extensions) == ACTIVE['extensions'] and extensions['worker.py'][2] == ACTIVE['worker'],
         'mlx_extension_list')
    for name, (size, mode, digest) in extensions.items():
        pinned(RELEASE/name, digest, 'mlx_extensions', mode=mode, size=size)

    # The full DSH runtime also includes a large Electron tree. The quick probe
    # checks the receipt, Python guards and MLX stack. Keep the full launch checks.
    receipt = json.loads(pinned(RECEIPT, BOOK, 'mlx_receipt', mode=0o400, data=True))
    roots = {ROOT/'parity/src', ROOT/'qwen', ROOT/'reuse'}
    sources = {Path(k): v for k, v in receipt.items()
               if Path(k).parent in roots and k.endswith('.py')}
    need(len(sources) == 55 and sources[ROOT/'qwen/driver_choice.py'][4] == DRIVER_CHOICE,
         'mlx_sources')
    dev = ROOT.stat().st_dev
    for path, (_, inode, ctime, size, digest) in sources.items():
        st = pinned(path, digest, 'mlx_sources', size=size)
        need((st.st_dev, st.st_ino, st.st_ctime_ns) == (dev, inode, ctime), 'mlx_identity')

    # Mirror qwen/kernels.py without importing the MLX worker.
    base = LAB/'qvk/lib/python3.14/site-packages/mlx'
    source = HOME/'eyelinux/benchmarks/eyelinux/qwen4'
    modules = {
        base/'lib/libmlx.so': '8b9cf42841721799401fb1d67e39af8517477370f37a47f3e7b2088e1b77a154',
        base/'core.cpython-314-aarch64-linux-gnu.so': '394de24066e5d6d7bea6471f9cf1889f86482aa2262f843b60368ce54b4860b4',
        base.parent/'mlx_lm/models/gated_delta.py': 'f69e837ea68641dbb06fdb5dcc024a9a7e1d9353f08ae58c05275253a0c39428',
        LAB/'q8/live/eye_q8.so': '0e5260c40b38b4cd58b77c9dfa64aec013e1fa7e09a7de4488df31078e3c84c1',
        LAB/'q8/live/eye_order.so': 'b434fc31999bcedae59da2fa1097d8e0c987b0aa5c6ab16dbd0d24158249f81f',
        LAB/'q8/live/eye_tape.so': '99b46014b80a9ea4df97cd8fb1d205a099f53b4c232eb905ecbb95c5c54064be',
        source.parent/'engine.py': 'dd7873e6933f1051789cba052d603bfda438b182926f03fbd5122da765c8d121',
        source/'run.py': '211d33c7fc0c7e0177bed00321b0709fff35152480de9cddb7fabde0fbe75c8f',
        source/'network.py': '76e01afdf13746d55a88b751c9d678bfe721bc570300293ea75ab98b453d0c9c',
        source/'checkpoint.py': '2aceeeaeed9354fe20ce414e8fc1acdd1c562ab271d2ecfe65d80f71b0ef570a',
        source/'codec.py': 'ef81b39b116567c623f1c75de5c5a0b91ce2c61e2cabc4f0f9d2746c4ab99347',
        source/'branch.py': 'bf8639923b08d328d95ae5d3a24b5f24b1aefe1b8ce4a5d60571d219a7d02747',
        source/'oq8.json': 'ab54be89a44e9658edee3ff5a933c057e3bbda5ece20d4346178de16f7493018',
    }
    for path, digest in modules.items():
        pinned(path, digest, 'mlx_runtime')
    return dict(sources=len(sources), extensions=len(extensions), runtime=len(modules))


def gguf():
    need((LAB/'qvk/bin/python').resolve(strict=True) == Path('/usr/bin/python3').resolve(strict=True),
         'gguf_interpreter')
    groups = assignments(launch('qwen4-fast'), 'PINS') + assignments(launch('qwen4-read'), 'PINS')
    need([len(g) for g in groups] == [26, 32, 33], 'gguf_receipts')
    pins = {}
    for group in groups:
        need(group.get('Projects/eyelinux/qwen/driver_choice.py') == DRIVER_CHOICE, 'gguf_policy')
        for name, digest in group.items():
            need(pins.setdefault(name, digest) == digest, 'gguf_conflicting_pins')
    for name, digest in pins.items():
        pinned(HOME/name, digest, 'gguf_sources')

    def receipt(name):
        path = GGUF/name
        return json.loads(pinned(path, pins[str(path.relative_to(HOME))], 'gguf_metadata', data=True))

    proof = receipt('binaries.json')
    system('/usr/lib/libshaderc_shared.so', proof['shaderc'], 'gguf_shaderc')
    pinned(GGUF/'shaderc.cmake', proof['override'], 'gguf_shaderc')
    pinned(ROOT/'parity/bin/borealis/deps/vulkan-headers/usr/include/vulkan/vulkan.hpp',
           proof['vulkan'], 'gguf_headers')
    folder = GGUF/'out/bin'
    need({p.name for p in folder.iterdir()} == set(proof['binaries']), 'gguf_library_set')
    seen = set()
    for name, item in proof['binaries'].items():
        real = (folder/name).resolve(strict=True)
        need(real == folder/item['real'], 'gguf_library_alias')
        if real not in seen:
            pinned(real, item['sha256'], 'gguf_libraries', size=item['size'])
            seen.add(real)

    for flavor in ('client', 'prefix'):
        meta = receipt(flavor + '/out/manifest.json')
        need(meta['llama'] == pins['Projects/eyelinux/summit/gguf/binaries.json'], 'gguf_build')
        system('/usr/bin/g++', meta['gcc'], 'gguf_compiler')
        for name, digest in meta['inputs'].items():
            pinned(GGUF/flavor/name, digest, 'gguf_inputs')
        pinned(GGUF/flavor/'out/engine', meta['engine'], 'gguf_engine', mode=0o500)
    directory(GGUF/'cache', 0o700, 'gguf_cache')
    return dict(receipts=len(groups), pins=len(pins), binaries=len(seen))
