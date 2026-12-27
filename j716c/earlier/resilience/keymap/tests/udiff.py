"""A strict unified-diff applier: exact line numbers and context, no fuzz, no offsets, in memory only.

Text before the first `--- a/...` / `+++ b/...` pair is the patch header; after it only file diffs may follow.
"""
import re

HUNK = re.compile(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


class PatchError(Exception):
    pass


def parse(text):
    """[(path, [(old_start, old_len, new_start, new_len, [(tag, line)])])]"""
    lines = text.splitlines(keepends=True)
    files, i = [], 0
    while i < len(lines) and not (lines[i].startswith('--- ') and i + 1 < len(lines) and lines[i + 1].startswith('+++ ')):
        i += 1
    while i < len(lines):
        old, new = lines[i].rstrip('\n'), lines[i + 1].rstrip('\n') if i + 1 < len(lines) else ''
        if not (old.startswith('--- a/') and new.startswith('+++ b/')) or old[6:] != new[6:]:
            raise PatchError(f'expected a ---/+++ file header at line {i + 1}: {old!r}')
        path, hunks = old[6:], []
        i += 2
        while i < len(lines) and lines[i].startswith('@@'):
            m = HUNK.fullmatch(lines[i].rstrip('\n'))
            if not m:
                raise PatchError(f'bad hunk header at line {i + 1}: {lines[i]!r}')
            os_, ol, ns, nl = int(m[1]), int(m[2] or 1), int(m[3]), int(m[4] or 1)
            i += 1
            body, o, n = [], 0, 0
            while o < ol or n < nl:
                if i >= len(lines):
                    raise PatchError(f'{path}: truncated hunk')
                line = lines[i]
                tag, rest = line[0], line[1:]
                if tag == ' ':
                    o, n = o + 1, n + 1
                elif tag == '-':
                    o += 1
                elif tag == '+':
                    n += 1
                else:
                    raise PatchError(f'{path}: unexpected line {i + 1} in hunk: {line!r}')
                if o > ol or n > nl or not line.endswith('\n'):
                    raise PatchError(f'{path}: hunk line counts do not match at line {i + 1}')
                body.append((tag, rest))
                i += 1
            hunks.append((os_, ol, ns, nl, body))
        if not hunks:
            raise PatchError(f'{path}: no hunks')
        files.append((path, hunks))
    if not files:
        raise PatchError('no file diffs')
    return files


def apply(text, sources, reverse=False):
    """Apply a patch to {path: text}; returns {path: new text} for the files it touches."""
    out = {}
    for path, hunks in parse(text):
        if path in out:
            raise PatchError(f'{path} appears twice in one patch')
        if path not in sources:
            raise PatchError(f'{path} is not available')
        old_lines = sources[path].splitlines(keepends=True)
        new_lines, pos = [], 0
        for os_, ol, ns, nl, body in hunks:
            if reverse:
                os_, ol, ns, nl = ns, nl, os_, ol
                body = [({'-': '+', '+': '-'}.get(t, t), s) for t, s in body]
            start = os_ - 1 if ol else os_
            if start < pos:
                raise PatchError(f'{path}: overlapping or unordered hunks at -{os_}')
            new_lines += old_lines[pos:start]
            pos = start
            if len(new_lines) != (ns - 1 if nl else ns):
                raise PatchError(f'{path}: hunk +{ns} does not start at line {len(new_lines) + 1} of the result')
            for tag, line in body:
                if tag in ' -':
                    if pos >= len(old_lines) or old_lines[pos] != line:
                        raise PatchError(f'{path}: line {pos + 1} does not match the patch: {line!r}')
                    pos += 1
                if tag in ' +':
                    new_lines.append(line)
        new_lines += old_lines[pos:]
        out[path] = ''.join(new_lines)
    return out
