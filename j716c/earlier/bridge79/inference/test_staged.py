"""Tests of the staged DT and module inspection using small in-memory inputs."""
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bindings as b
import staged


def u32(*numbers):
    return struct.pack('>'+'I'*len(numbers), *numbers)


def align(value):
    return value + b'\0' * (-len(value) % 4)


def dtb(label=b'apple,j716c', cards=1):
    root = label + b'\0apple,t6050\0apple,arm-platform\0'
    gpu = b'apple,agx-g17c\0apple,agx-g17s\0'
    name = b'compatible\0'
    node = u32(1) + align(b'gpu\0') + u32(3, len(gpu), 0) + align(gpu) + u32(2)
    body = u32(1, 0, 3, len(root), 0) + align(root) + node*cards + u32(2, 9)
    return u32(0xd00dfeed, 40+len(body)+len(name), 40, 40+len(body),
               0, 17, 16, 0, len(name), len(body)) + body + name


def module(release):
    strings = b'\0.strtab\0.note.gnu.build-id\0.modinfo\0'
    note = bytes.fromhex('040000001400000003000000474e5500'+b.AURORA[release][0])
    info = b'vermagic=' + release.encode() + b' SMP preempt mod_unload aarch64\0'
    table = bytearray(64*5)
    table[:6] = b'\x7fELF\x02\x01'
    struct.pack_into('<H', table, 18, 183)
    struct.pack_into('<Q', table, 40, 64)
    struct.pack_into('<HHH', table, 58, 64, 4, 1)
    for i, (name, value) in enumerate([(b'.strtab', strings), (b'.note.gnu.build-id', note),
                                        (b'.modinfo', info)], 2):
        struct.pack_into('<IIQQQQ', table, i*64, strings.index(name), 1, 0, 0, len(table), len(value))
        table.extend(value)
    return bytes(table) + b'gpu_memory\0user_committed %llu\n\0held_limit %llu\n\0'


class Staged(unittest.TestCase):
    def test_identity(self):
        staged.tree(dtb())
        for sample in (dtb(b'apple,j716s'), dtb(cards=2), dtb(cards=0), dtb()[0:-1],
                       dtb().replace(b'agx-g17s', b'agx-g17x'), dtb().replace(b'compatible', b'compatible'[::-1])):
            self.assertRaises(b.Mismatch, staged.tree, sample)

    def test_module(self):
        for release in (b.PREVIOUS, b.TRIAL):
            good = module(release)
            staged.module(good, release)
            for sample in (good.replace(b'user_committed', b'user_residency'),
                           good.replace(b'held_limit', b'hold_limit'),
                           good.replace(b'gpu_memory', b'gpu_window'),
                           good.replace(b'vermagic=', b'badmagic='),
                           good.replace(b'\x7fELF\x02\x01', b'\x7fELF\x01\x01')):
                self.assertRaises(b.Mismatch, staged.module, sample, release)
        self.assertRaises(b.Mismatch, staged.module, module(b.TRIAL), b.PREVIOUS)
        self.assertRaises(b.Mismatch, staged.module, module(b.PREVIOUS), b.TRIAL)


if __name__ == '__main__':
    unittest.main()
