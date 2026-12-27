#!/usr/bin/python3 -I
"""Wrap a flat x86-64 code blob (position independent, entry at offset 0) into a minimal static ELF64 executable
with section headers, for translators such as box64. Usage: mkelf.py CODE.bin OUT"""
import struct, sys
code = open(sys.argv[1], 'rb').read()
BASE, CODE_OFF = 0x400000, 0x100
shstr = b'\0.text\0.shstrtab\0'
shstr_off = CODE_OFF + len(code)
sh_off = (shstr_off + len(shstr) + 7) & ~7
end = sh_off + 3 * 64
ehdr = struct.pack('<16sHHIQQQIHHHHHH', b'\x7fELF\x02\x01\x01' + b'\0' * 9, 2, 62, 1, BASE + CODE_OFF, 64, sh_off,
                   0, 64, 56, 1, 64, 3, 2)
phdr = struct.pack('<IIQQQQQQ', 1, 5, 0, BASE, BASE, shstr_off, shstr_off, 0x1000)
sh = [b'\0' * 64,
      struct.pack('<IIQQQQIIQQ', 1, 1, 6, BASE + CODE_OFF, CODE_OFF, len(code), 0, 0, 16, 0),
      struct.pack('<IIQQQQIIQQ', 7, 3, 0, 0, shstr_off, len(shstr), 0, 0, 1, 0)]
img = bytearray(end)
img[0:64] = ehdr
img[64:120] = phdr
img[CODE_OFF:CODE_OFF + len(code)] = code
img[shstr_off:shstr_off + len(shstr)] = shstr
img[sh_off:end] = b''.join(sh)
open(sys.argv[2], 'wb').write(img)
