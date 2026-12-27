#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-only
"""Extract or compare C function definitions between two kernel trees.

  fnx.py show FILE NAME...          print each definition found in FILE
  fnx.py diff OLD NEW NAME...       unified diff of each definition, OLD vs NEW
  fnx.py list FILE REGEX            names of definitions matching REGEX

Definitions are found by a line that starts at column 0 with a return type
and NAME( and is followed by a body in braces; braces in strings, character
constants and comments are skipped. Read-only; standard library only.
"""
import difflib
import re
import sys


def _strip(src):
    """Blank out comments, strings and char constants, keeping offsets."""
    out = list(src)
    i, n = 0, len(src)
    while i < n:
        c = src[i]
        if src.startswith('/*', i):
            j = src.find('*/', i + 2)
            j = n if j < 0 else j + 2
            for k in range(i, j):
                if out[k] != '\n':
                    out[k] = ' '
            i = j
        elif src.startswith('//', i):
            j = src.find('\n', i)
            j = n if j < 0 else j
            for k in range(i, j):
                out[k] = ' '
            i = j
        elif c in '"\'':
            j = i + 1
            while j < n and src[j] != c:
                j += 2 if src[j] == '\\' else 1
            for k in range(i + 1, min(j, n)):
                if out[k] != '\n':
                    out[k] = ' '
            i = j + 1
        else:
            i += 1
    return ''.join(out)


def definitions(src):
    """Yield (name, start, end) for each top-level function definition."""
    clean = _strip(src)
    head = re.compile(r'^(?!\s)(?:[A-Za-z_][\w \t\*]*?[\s\*])?([A-Za-z_]\w*)\s*\(', re.M)
    pos = 0
    while True:
        m = head.search(clean, pos)
        if not m:
            return
        name = m.group(1)
        # Find the matching ')' then require '{' before any ';'.
        depth, i = 0, m.end() - 1
        while i < len(clean):
            if clean[i] == '(':
                depth += 1
            elif clean[i] == ')':
                depth -= 1
                if depth == 0:
                    break
            i += 1
        j = i + 1
        while j < len(clean) and clean[j] not in '{;':
            j += 1
        if j >= len(clean) or clean[j] == ';' or name in ('if', 'for', 'while', 'switch'):
            pos = m.end()
            continue
        depth, k = 0, j
        while k < len(clean):
            if clean[k] == '{':
                depth += 1
            elif clean[k] == '}':
                depth -= 1
                if depth == 0:
                    break
            k += 1
        yield name, m.start(), k + 1
        pos = k + 1


def find(src, name):
    return [src[s:e] for n, s, e in definitions(src) if n == name]


def main(argv):
    if len(argv) < 3:
        print(__doc__)
        return 2
    cmd = argv[1]
    if cmd == 'show':
        src = open(argv[2], encoding='utf-8', errors='replace').read()
        for name in argv[3:]:
            bodies = find(src, name)
            print(f'// {name}: {len(bodies)} definition(s)')
            for b in bodies:
                print(b)
        return 0
    if cmd == 'list':
        src = open(argv[2], encoding='utf-8', errors='replace').read()
        rx = re.compile(argv[3])
        for n, s, _ in definitions(src):
            if rx.search(n):
                print(f'{src.count(chr(10), 0, s) + 1}:{n}')
        return 0
    if cmd == 'diff':
        old = open(argv[2], encoding='utf-8', errors='replace').read()
        new = open(argv[3], encoding='utf-8', errors='replace').read()
        for name in argv[4:]:
            a, b = find(old, name), find(new, name)
            if not a and not b:
                print(f'// {name}: absent from both')
                continue
            if a == b:
                print(f'// {name}: unchanged')
                continue
            print(f'// {name}: old {len(a)} new {len(b)} definition(s)')
            sys.stdout.writelines(difflib.unified_diff(
                '\n'.join(a).splitlines(True), '\n'.join(b).splitlines(True),
                f'old/{name}', f'new/{name}', n=2))
            print()
        return 0
    print(__doc__)
    return 2


if __name__ == '__main__':
    sys.exit(main(sys.argv))
