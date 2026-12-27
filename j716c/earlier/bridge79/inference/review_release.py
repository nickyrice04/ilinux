#!/usr/bin/python3 -IB
"""Prepare a review-only change to the paired MLX/DSH inventory. Writes nothing."""
import ast
import difflib
import hashlib
import json
from pathlib import Path
import pprint
import re
import sys

HERE = Path(__file__).resolve().parent
sys.dont_write_bytecode = True
sys.path.insert(0, str(HERE))
import bindings as b
from bindings import need
from reviewed_mlx import BASELINE

APP = 'eyelinux-dsh'
CLI = 'eyelinux-qwen4'


def normalized(code, folder, extras, cli):
    """Ignore release literals only. Compare all control flow to the archived pair."""
    need(code.startswith(b'#!/usr/bin/python3 -IB\n'), 'launcher_interpreter')
    compile(code, '<review-only>', 'exec')
    parsed = ast.parse(code)
    seen = set()
    for statement in parsed.body:
        if isinstance(statement, ast.Assign) and len(statement.targets) == 1:
            name = getattr(statement.targets[0], 'id', None)
            if name not in ('RELEASE', 'EXTRA', 'VERSION'):
                continue
            need(name not in seen, 'duplicate_release_field')
            seen.add(name)
            if name == 'RELEASE':
                target = ast.parse('Path(' + repr(str(folder)) + ')', mode='eval').body
                need(ast.dump(target) == ast.dump(statement.value), 'wrong_release_directory')
            if name == 'EXTRA':
                values = ast.literal_eval(statement.value)
                need({k: list(v) for k, v in values.items()} == extras, 'launcher_manifest_mismatch')
            if name == 'VERSION':
                need(ast.literal_eval(statement.value) == folder.name, 'wrong_release_version')
            statement.value = ast.Constant(None)
    need(seen == ({'RELEASE', 'EXTRA', 'VERSION'} if cli else {'RELEASE', 'EXTRA'}), 'missing_release_field')
    need(b.assignments(code, 'PIN') == [b.BOOK], 'changed_runtime_receipt')
    return ast.dump(parsed), ast.unparse(parsed)+'\n'


def release(name, manifest):
    need(re.fullmatch('q4-[a-z0-9_]{8}', name) is not None and re.fullmatch('[0-9a-f]{64}', manifest) is not None,
         'invalid_release_or_digest')
    folder = b.AI/'dist'/name
    b.directory(folder.parent, 0o700, 'release_parent')
    b.directory(folder, 0o500, 'release_directory')
    record = json.loads(b.pinned(folder/'release.json', manifest, 'manifest', data=True, mode=0o400))
    need(record['base'] == b.PARENT and record['child'] == b.CHILD, 'changed_release_base')
    files = record['files']
    need(4 <= len(files) <= 192, 'inventory_size')
    main = {}
    for key, (size, mode, sha) in files.items():
        need(re.fullmatch(r'(native/)?[A-Za-z0-9_.-]+', key)
             and not set(key.split('/')).intersection(('.', '..')) and key != 'release.json'
             and type(size) is int and size > 0 and type(mode) is int
             and mode in (0o400, 0o500) and re.fullmatch('[0-9a-f]{64}', sha), 'inventory_entry')
        if key in (APP, CLI):
            need(mode == 0o500, 'launcher_mode')
        result = b.pinned(folder/key, sha, 'release_file', size=size, mode=mode, data=key in (APP, CLI))
        if key in (APP, CLI):
            main[key] = result
    if (folder/'native').exists():
        b.directory(folder/'native', 0o500, 'native_directory')
    actual = {str(p.relative_to(folder)) for p in folder.rglob('*') if p.is_symlink() or not p.is_dir()}
    need(actual == set(files) | {'release.json'}, 'untracked_files')
    extras = {k: v for k, v in files.items() if k not in (APP, CLI)}
    pin = dict(name=name, meta=manifest, launcher=files[APP][2], command=files[CLI][2],
               worker=files['worker.py'][2], extensions=len(extras),
               modules=[k for k in files if k.startswith('eye_') and k.endswith('.so')])
    bodies = [normalized(main[k], folder, extras, k == CLI) for k in (APP, CLI)]
    return pin, bodies


def inspect(name, digest):
    archived, expected = release(BASELINE['name'], BASELINE['meta'])
    need(archived == BASELINE, 'archive_mismatch')
    current, observed = release(name, digest)
    diff = ''
    if expected != observed:
        for key, old, new in zip((APP, CLI), expected, observed, strict=True):
            diff += ''.join(difflib.unified_diff(old[1].splitlines(True), new[1].splitlines(True),
                                                  'baseline/'+key, name+'/'+key))
        need(diff, 'inspect_unrepresented_ast_change')
    review = hashlib.sha256(json.dumps([BASELINE, current, expected, observed],
                                      sort_keys=True).encode()).hexdigest()
    return current, diff, review


def review(name, digest, reviewed=None):
    current, diff, checksum = inspect(name, digest)
    if diff or reviewed is not None:
        need(reviewed == checksum, 'launcher_logic_changed_review_manually')
    return current


def proposed(pin):
    old = (HERE/'reviewed_mlx.py').read_text()
    prefix, marker, _ = old.partition('\nACTIVE = ')
    need(marker, 'missing_active_marker')
    value = 'BASELINE' if pin == BASELINE else pprint.pformat(pin, sort_dicts=False, width=110)
    new = prefix + marker + value + '\n'
    path = 'summit/bridge79/inference/reviewed_mlx.py'
    return ''.join(difflib.unified_diff(old.splitlines(True), new.splitlines(True), 'a/'+path, 'b/'+path))


def main(args):
    options = args[2:]
    if len(args) < 2 or (options not in ([], ['--diff'], ['--inspect']) and
        not (len(options) in (2, 3) and options[0] == '--reviewed' and
             re.fullmatch('[0-9a-f]{64}', options[1]) and options[2:] in ([], ['--diff']))):
        return dict(exit=2, usage='review_release.py RELEASE MANIFEST_SHA256 '
                    '[--inspect | [--reviewed CHECKSUM] [--diff]]', authorized=False)
    try:
        if options == ['--inspect']:
            current, change, checksum = inspect(*args[:2])
            print(change or 'Both normalized launchers match the baseline.')
            print(json.dumps(dict(authorized=False, proposal=current, review_sha256=checksum,
                                  changed=bool(change), worker_review='separate'), sort_keys=True))
            return None
        reviewed = options[1] if len(options) >= 2 else None
        pin = review(*args[:2], reviewed)
        diff = proposed(pin)
        if '--diff' in options:
            sys.stdout.write(diff)
            return None
        return dict(exit=0, authorized=False, observed=pin, already_pinned=not diff,
                    launcher_control_flow='matches_baseline' if reviewed is None else 'manually_confirmed',
                    worker_review='separate')
    except b.Mismatch as exc:
        return dict(exit=1, authorized=False, reason=str(exc))
    except (OSError, ValueError, KeyError, TypeError, IndexError, RuntimeError, SyntaxError, AttributeError):
        return dict(exit=2, authorized=False, reason='incomplete_release')


if __name__ == '__main__':
    output = main(sys.argv[1:])
    if output is not None:
        print(json.dumps(output, sort_keys=True))
        raise SystemExit(output['exit'])
