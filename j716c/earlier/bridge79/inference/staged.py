#!/usr/bin/python3 -IB
"""Check the exact local 79 bundle and staged module tree without using the ESP."""
import hashlib
import json
from pathlib import Path
import struct
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import bindings as b
from bindings import need
from probe import check_gpu_note

BUNDLE = b.ROOT/'summit/kernel/bundles/eye79'
MODULE = 'kernel/drivers/gpu/drm/asahi/aurora.ko'
DTB = 'dtbs/t6050-j716c.dtb'
HANDOFF = 'efi/aurora/eye79/t6050-j716c-j716s.dtb'


def tree(blob):
    # Hash the root compatible property as driver_choice.stock does on the live tree.
    magic, size, start, strings, *_, ns, nb = struct.unpack_from('>10I', blob)
    need(magic == 0xd00dfeed and size == len(blob) and start+nb <= size and strings+ns <= size, 'dtb_header')
    names = blob[strings:strings+ns]
    pos = start
    stack = []
    roots = []
    gpu = []
    while pos < start+nb:
        token, = struct.unpack_from('>I', blob, pos)
        pos += 4
        if token == 1:
            stop = blob.index(0, pos, start+nb)
            stack.append(blob[pos:stop])
            pos = (stop+4) & ~3
        elif token == 2:
            stack.pop()
        elif token == 3:
            n, key = struct.unpack_from('>II', blob, pos)
            pos += 8
            need(pos+n <= start+nb, 'dtb_length')
            if names[key:names.index(0, key)] == b'compatible':
                value = blob[pos:pos+n]
                if stack == [b'']:
                    roots.append(hashlib.sha256(value).hexdigest())
                if b'apple,agx-g17c' in value.split(b'\0'):
                    gpu.append(value)
            pos = (pos+n+3) & ~3
        elif token == 9:
            need(not stack and roots == [b.BOARD] and
                 gpu == [b'apple,agx-g17c\0apple,agx-g17s\0'], 'dtb_identity')
            return
        else:
            need(token == 4, 'dtb_tokens')
    raise b.Mismatch('dtb_end')


def module(blob, release):
    need(blob.startswith(b'\x7fELF\x02\x01') and struct.unpack_from('<H', blob, 18) == (183,), 'module_elf')
    offset, = struct.unpack_from('<Q', blob, 40)
    stride, count, strings = struct.unpack_from('<HHH', blob, 58)
    need(stride == 64 and 0 < strings < count and offset+count*stride <= len(blob), 'module_header')

    def section(index):
        name, kind, _, _, start, n = struct.unpack_from('<IIQQQQ', blob, offset+index*stride)
        return name, kind, start, n

    _, _, start, n = section(strings)
    names = blob[start:start+n]
    found = {}
    for index in range(1, count):
        label, _, start, n = section(index)
        name = names[label:names.index(0, label)]
        if name in (b'.note.gnu.build-id', b'.modinfo'):
            need(name not in found and start+n <= len(blob), 'module_sections')
            found[name] = blob[start:start+n]
    check_gpu_note(release, found[b'.note.gnu.build-id'])
    need(('vermagic=' + release + ' SMP preempt mod_unload aarch64').encode()
         in found[b'.modinfo'].split(b'\0'), 'module_vermagic')
    # Presence of the format strings is a weak static check. The live probe reads and
    # parses actual data, and the original supervisors must repeat it under load.
    for token in (b'gpu_memory\0', b'user_committed %llu\n\0', b'held_limit %llu\n\0'):
        need(token in blob, 'module_counter_formats')


def inspect():
    plan = json.loads(b.pinned(b.PLAN, b.PLAN_SHA, 'plan', data=True))
    files = json.loads(b.pinned(BUNDLE/'bundle.json', plan['bundle']['bundle_json_sha256'],
                                'bundle', data=True))
    need(files['release'] == plan['release'] == b.TRIAL and files['slot'] == plan['slot']
         and files['files_sha256'] == plan['bundle']['files_sha256'] and
         files['module_tree_sha256'] == plan['root']['tree_sha256'], 'bundle_binding')
    root = Path('/usr/lib/modules')/b.TRIAL
    digest, size = files['files']['root'+str(root/MODULE)]
    need(digest == b.AURORA[b.TRIAL][1], 'planned_module')
    for release in (b.PREVIOUS, b.TRIAL):
        blob = b.pinned(Path('/usr/lib/modules')/release/MODULE, b.AURORA[release][1],
                        'module_bytes', owner=0, size=size if release == b.TRIAL else None,
                        data=True, cap=12<<20)
        module(blob, release)
    digest, size = files['files']['root'+str(root/DTB)]
    tree(b.pinned(root/DTB, digest, 'packaged_board', size=size, owner=0, data=True))
    digest, size = files['files'][HANDOFF]
    need(digest == plan['expect']['measurements']['esp-dtb'], 'handoff_pin')
    tree(b.pinned(BUNDLE/HANDOFF, digest, 'handoff_board', size=size, data=True))
    return ['bundle_binding', '58_and_79_module_id', 'vermagic', 'counter_format_strings',
            'packaged_board_and_gpu', 'handoff_board_and_gpu']


if __name__ == '__main__':
    out = dict(schema='bridge79.inference.staged/1', authorized=False,
               untested=['trial_boot', 'live_counter_values', 'vulkan_compute', 'inference'])
    try:
        if len(sys.argv) != 1:
            raise ValueError('no arguments')
        out.update(checks=inspect(), verdict='pass', exit=0)
    except b.Mismatch as exc:
        out.update(reason=str(exc), verdict='regression', exit=1)
    except (OSError, ValueError, KeyError, IndexError, TypeError, RuntimeError, struct.error):
        out.update(reason='staged_input_unavailable', verdict='unavailable', exit=2)
    print(json.dumps(out, sort_keys=True))
    raise SystemExit(out['exit'])
