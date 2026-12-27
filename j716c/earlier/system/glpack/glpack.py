#!/usr/bin/python3 -IB
"""Assemble and check the M5 native GL patch series, as source text only.

  glpack.py check              compare everything with manifest.json; exit 1 on any difference
  glpack.py list               show the testing variants and the warnings
  glpack.py render             print a fresh manifest (redirect it yourself to accept a change)
  glpack.py assemble VARIANT   write out/VARIANT/: the patched files, the patches in order, SHA256SUMS
  glpack.py verify VARIANT DIR compare the driver files of an exported Mesa tree with a variant

It starts no program, opens no network connection and writes only under out/.
A variant is a testing step. Nothing here approves, promotes or installs one.
"""
import hashlib
import json
import os
import pathlib
import re
import shutil
import stat
import sys

HERE = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import gitblob  # noqa: E402

SUMMIT = HERE.parent.parent
DRIVER = 'src/gallium/drivers/asahi/'
HUNK = re.compile(r'@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


class Refused(Exception):
    pass


def sha(data):
    return hashlib.sha256(data if isinstance(data, bytes) else data.encode()).hexdigest()


# Patches

def clean(path, prefix):
    """The path of a ---/+++ line: no timestamp, inside the tree."""
    path = path.split('\t')[0]
    if path == '/dev/null':
        return None
    if not path.startswith(prefix) or path[2:].startswith('/') or {'', '.', '..'} & set(path[2:].split('/')):
        raise Refused(f'unsafe path {path!r}')
    return path[2:]


def parse(text, name):
    """[(path, creates, [(old start, old lines, new lines)])]. Refuses what it does not know."""
    if '\r' in text or not text.endswith('\n'):
        raise Refused(f'{name}: line endings')
    lines, out, i = text.split('\n')[:-1], [], 0
    while i < len(lines) and not (lines[i].startswith('--- ') and lines[i + 1:] and lines[i + 1].startswith('+++ ')):
        if lines[i].startswith(('@@', 'GIT binary', 'rename ', 'copy ', 'old mode', 'new mode', 'deleted file')):
            raise Refused(f'{name}:{i + 1}: {lines[i]}')
        i += 1
    while i < len(lines):
        if lines[i].startswith(('diff --git ', 'index ', 'new file mode 100644')):
            i += 1
            continue
        if not (lines[i].startswith('--- ') and lines[i + 1:] and lines[i + 1].startswith('+++ ')):
            raise Refused(f'{name}:{i + 1}: unexpected {lines[i][:40]!r}')
        old, new, hunks = clean(lines[i][4:], 'a/'), clean(lines[i + 1][4:], 'b/'), []
        if new is None or old not in (None, new):
            raise Refused(f'{name}: deletes or renames a file')
        i += 2
        while i < len(lines) and (m := HUNK.match(lines[i])):
            left, right = int(m[2] or 1), int(m[4] or 1)
            a, b, i = [], [], i + 1
            while len(a) < left or len(b) < right:
                if i == len(lines) or lines[i][:1] not in (' ', '-', '+'):
                    raise Refused(f'{name}:{i + 1}: hunk is shorter than its header')
                a += [lines[i][1:]] * (lines[i][0] != '+')
                b += [lines[i][1:]] * (lines[i][0] != '-')
                i += 1
            if (len(a), len(b)) != (left, right) or a == b:
                raise Refused(f'{name}: hunk does not match its header')
            hunks.append((int(m[1]), a, b))
        if not hunks or old is None and (len(hunks) != 1 or hunks[0][1]):
            raise Refused(f'{name}: no usable hunks for {new}')
        if new in [path for path, *_ in out]:
            raise Refused(f'{name}: {new} appears twice')
        out.append((new, old is None, hunks))
    if not out:
        raise Refused(f'{name}: no changes')
    return out


def apply(tree, changes, name, base, reverse=False):
    """(new tree, [(path, hunk, lines moved)]). Exact context, one possible place, nothing partial."""
    tree, moved = dict(tree), []
    for path, creates, hunks in changes:
        if creates:
            body = '\n'.join(hunks[0][2]) + '\n'
            if reverse:
                if tree.get(path) != body:
                    raise Refused(f'{name}: {path} is not what it created')
                del tree[path]
            elif path in tree or base(path) is not None:
                raise Refused(f'{name}: {path} already exists')
            else:
                tree[path] = body
            continue
        text = tree[path] if path in tree else base(path)
        if text is None:
            raise Refused(f'{name}: {path} does not exist')
        grown = 0
        for n, (start, old, new) in enumerate(hunks, 1):
            if reverse:
                old, new, start = new, old, start + grown
            # Search with a newline in front, so that a hunk starts at a line.
            a, b, text = '\n' + '\n'.join(old) + '\n', '\n' + '\n'.join(new) + '\n', '\n' + text
            at = text.find(a)
            if at < 0 or text.find(a, at + 1) >= 0:
                raise Refused(f"{name}: hunk {n} of {path} fits {'no place' if at < 0 else 'more than one place'}")
            if not reverse:
                shift = text.count('\n', 0, at) + 1 - start - grown
                moved += [(path, n, shift)] if shift else []
            text = (text[:at] + b + text[at + len(a):])[1:]
            grown += len(new) - len(old)
        tree[path] = text
    return tree, moved


# The series

def ordered(names, patches):
    """Refuse a list that breaks a rule of the series."""
    known = {p['id']: p for p in patches}
    for i, name in enumerate(names):
        if name not in known:
            raise Refused(f'unknown patch {name}')
        if name in names[:i]:
            raise Refused(f'{name} is listed twice')
        for other in known[name].get('after', []):
            if other not in names[:i]:
                raise Refused(f'{name} must come after {other}')
        for other in known[name].get('with', []):
            if other not in names:
                raise Refused(f'{name} is not tested without {other}')
        for other in known[name].get('never_with', []):
            if other in names:
                raise Refused(f'{name} and {other} exclude each other')


def regular(path):
    """Bytes of a plain file inside summit/, reached without symlinks."""
    path = SUMMIT / path
    if path.resolve() != path or not stat.S_ISREG(path.lstat().st_mode):
        raise Refused(f'{path}: not a plain file')
    return path.read_bytes()


def inventory(folders):
    """sha256 of every file in the source folders. Reads only."""
    out = {}
    for folder in folders:
        for path in sorted((SUMMIT / folder).rglob('*')):
            mode = path.lstat().st_mode
            if stat.S_ISREG(mode):
                out[str(path.relative_to(SUMMIT))] = sha(path.read_bytes())
            elif not stat.S_ISDIR(mode):
                raise Refused(f'{path}: neither a file nor a directory')
    return out


class Series:
    def __init__(self, spec=None):
        self.spec = spec or json.loads((HERE / 'series.json').read_text())
        self.patches = {p['id']: p for p in self.spec['patches']}
        self.variants = {v['name']: v for v in self.spec['variants']}
        self.blobs, self.text, self.changes = {}, {}, {}
        scenes = self.spec['scenes']
        for p in self.spec['patches'] + scenes['patches']:
            data = regular(p['file'])
            if sha(data) != p['sha256']:
                raise Refused(f"{p['file']}: changed since it was pinned")
            self.text[p['id']] = data.decode()
            self.changes[p['id']] = parse(self.text[p['id']], p['id'])
        self.clone = gitblob.Clone(SUMMIT / self.spec['clone'])
        if self.clone.tree(self.spec['commit']) != self.spec['tree']:
            raise Refused('the commit has another tree')
        self.rules()

    def rules(self):
        seen = {}
        for v in self.spec['variants']:
            ordered(v['patches'], self.spec['patches'])
            key = frozenset(v['patches'])
            if key in seen:
                raise Refused(f"{v['name']} repeats {seen[key]}")
            seen[key] = v['name']
            if not v['patches']:
                continue
            control = self.variants.get(v.get('control'))
            if control is None or not set(control['patches']) < key:
                raise Refused(f"{v['name']}: its control is not a smaller variant")
            risks = {self.patches[p]['risk'] for p in key - set(control['patches'])}
            if len(risks) != 1:
                raise Refused(f"{v['name']}: {len(risks)} risks change at once")

    def base(self, path):
        """Text of a pinned Mesa file, or None if the commit has none."""
        if path not in self.blobs:
            try:
                name, data = self.clone.file(self.spec['commit'], path)
                self.blobs[path] = name, data.decode()
            except gitblob.Missing:
                self.blobs[path] = None, None
        return self.blobs[path][1]

    def build(self, names):
        tree, moved = {}, []
        for name in names:
            tree, m = apply(tree, self.changes[name], name, self.base)
            moved += [(name, *x) for x in m]
        return tree, moved

    def paths(self):
        return sorted({path for p in self.patches for path, *_ in self.changes[p]})

    def scenes(self):
        s = self.spec['scenes']
        data = regular(s['file'])
        if sha(data) != s['sha256']:
            raise Refused(f"{s['file']}: changed since it was pinned")
        base, out = {'glmatrix.c': data.decode()}, {}
        both = [p['id'] for p in s['patches']]
        for names in ([both[0]], [both[1]], both):
            tree = dict(base)
            for name in names:
                tree, _ = apply(tree, self.changes[name], name, base.get)
            out['+'.join(names)] = sha(tree['glmatrix.c'])
        return out

    def warnings(self):
        out = []
        numbers = {}
        for p in self.spec['patches']:
            number = re.match(r'\d{4}(?=-)', pathlib.PurePath(p['file']).name)
            if number:
                numbers.setdefault(number[0], []).append(p['id'])
            else:
                out.append(f"{p['id']}: the file name has no series number")
            if not re.search(r'^Subject: ', self.text[p['id']].split('\n--- ')[0], re.M):
                out.append(f"{p['id']}: no Subject line")
            if p.get('gap'):
                out.append(f"{p['id']}: {p['gap']}")
            for path, _, hunks in self.changes[p['id']]:
                for _, old, new in hunks:
                    bad = [x for x in new if x not in old and (x != x.rstrip() or '\t' in x)]
                    if bad:
                        out.append(f"{p['id']}: adds {len(bad)} lines with stray whitespace to {path}")
        out += [f'number {n} is used by {" and ".join(ids)}; use the ids' for n, ids in sorted(numbers.items()) if len(ids) > 1]
        return out

    def manifest(self):
        before = inventory(self.spec['folders'])
        files = {path: {'blob': self.blobs[path][0], 'sha256': sha(text)} if (text := self.base(path)) is not None else None
                 for path in self.paths()}
        variants = {}
        for v in self.spec['variants']:
            tree, moved = self.build(v['patches'])
            variants[v['name']] = {
                'patches': v['patches'], 'files': {path: sha(text) for path, text in sorted(tree.items())},
                'hunks_moved': [f'{name}: {path.removeprefix(DRIVER)} hunk {n}, {shift:+d} lines' for name, path, n, shift in moved]}
        result = {'commit': self.spec['commit'], 'tree': self.spec['tree'], 'series_sha256': sha((HERE / 'series.json').read_bytes()),
                  'base': files, 'variants': variants, 'scenes': self.scenes(), 'warnings': self.warnings(), 'inventory': before}
        if inventory(self.spec['folders']) != before:
            raise Refused('a source folder changed while it was being read')
        return result


def differences(want, got, at=''):
    if isinstance(want, dict) and isinstance(got, dict):
        for key in sorted(want.keys() | got.keys()):
            here = f'{at} > {key}' if at else key
            if key not in got:
                yield f'{here}: gone'
            elif key not in want:
                yield f'{here}: new'
            else:
                yield from differences(want[key], got[key], here)
    elif want != got:
        yield f'{at}: expected {str(want)[:90]}, found {str(got)[:90]}'


def assemble(series, name, out=None):
    out = out or HERE / 'out'
    v = series.variants.get(name)
    if v is None:
        raise Refused(f'no variant {name}')
    saved = json.loads((HERE / 'manifest.json').read_text())['variants'][name]
    tree, _ = series.build(v['patches'])
    if {path: sha(text) for path, text in tree.items()} != saved['files']:
        raise Refused(f'{name}: does not match manifest.json')
    if out.is_symlink() or out.resolve() != out or HERE not in out.parents:
        raise Refused('output must stay inside glpack')
    target, work = out / name, out / f'.{name}.partial'
    if target.exists() or work.exists():
        raise Refused(f'{target if target.exists() else work} exists; remove it yourself')
    files = {f'tree/{path}': text for path, text in tree.items()}
    files |= {f'patches/{i:02}-{p}.patch': series.text[p] for i, p in enumerate(v['patches'], 1)}
    files['VARIANT.json'] = json.dumps({'commit': series.spec['commit'], 'use': 'testing only', **v}, indent=1) + '\n'
    files['SHA256SUMS'] = ''.join(f'{sha(text)}  {path}\n' for path, text in sorted(files.items()))
    work.mkdir(mode=0o700, parents=True)
    try:
        for path, text in files.items():
            (work / path).parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            (work / path).write_bytes(text.encode())
        for path, text in files.items():
            if (work / path).read_bytes() != text.encode():
                raise Refused(f'{path}: wrong after writing')
        os.rename(work, target)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return target


def verify(series, name, folder):
    """Differences between an exported tree and a variant, over every file the series can touch."""
    if name not in series.variants:
        raise Refused(f'no variant {name}')
    tree, _ = series.build(series.variants[name]['patches'])
    for path in series.paths():
        want, file = tree.get(path, series.base(path)), pathlib.Path(folder) / path
        if file.is_symlink() or file.exists() and not file.is_file():
            yield f'{path}: not a plain file'
        elif want is None:
            if file.exists():
                yield f'{path}: should not exist'
        elif not file.exists():
            yield f'{path}: missing'
        elif sha(file.read_bytes()) != sha(want):
            yield f'{path}: differs from {name}'


def main(args):
    usage = {'check': 1, 'list': 1, 'render': 1, 'assemble': 2, 'verify': 3}
    if not args or usage.get(args[0]) != len(args):
        print(__doc__)
        return 2
    try:
        series = Series()
        if args[0] == 'render':
            print(json.dumps(series.manifest(), indent=1))
        elif args[0] == 'check':
            found = list(differences(json.loads((HERE / 'manifest.json').read_text()), series.manifest()))
            print('\n'.join(found) or f'ok: {len(series.variants)} variants, {len(series.paths())} driver files, nothing changed')
            return bool(found)
        elif args[0] == 'list':
            for v in series.spec['variants']:
                extra = [p for p in v['patches'] if p not in series.variants.get(v.get('control'), {'patches': []})['patches']]
                print(f"{v['name']:26} {v.get('control', '-'):18} + {', '.join(extra) or 'nothing'}")
            print('\nWarnings:', *series.warnings(), sep='\n- ')
        elif args[0] == 'assemble':
            print(assemble(series, args[1]))
        else:
            found = list(verify(series, args[1], args[2]))
            print('\n'.join(found) or f'ok: {args[2]} has the driver files of {args[1]}')
            return bool(found)
    except (Refused, gitblob.Missing, ValueError, OSError) as error:
        print(f'refused: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
