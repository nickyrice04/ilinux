#!/usr/bin/python3 -IB
"""Optional on-host audit of the Python probe and CLI contract. No launcher or model runs."""
import contextlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import sys
import time

HERE = Path(__file__).resolve().parent
DENY = {'subprocess.Popen', 'os.exec', 'os.fork', 'os.posix_spawn', 'os.system', 'os.remove',
        'os.rename', 'os.link', 'os.symlink', 'os.truncate', 'os.chown', 'os.chmod', 'os.mkdir',
        'os.rmdir', 'os.utime', 'os.setxattr', 'ctypes.dlopen', 'fcntl.flock', 'socket.__new__'}
WRITE = os.O_CREAT | os.O_TRUNC | os.O_APPEND | os.O_WRONLY | os.O_RDWR
events = 0


class Forbidden(BaseException):
    pass


def audit(event, args):
    global events
    if event in DENY:
        raise Forbidden()
    if event != 'open':
        return
    path, _, flags = args
    events += 1
    if flags & WRITE:
        raise Forbidden()
    if isinstance(path, int):
        return
    name = os.fsdecode(path)
    if name.startswith('/proc/self/fd/'):
        name = os.readlink(name)
    if (name.startswith('/dev/') or name.endswith(('.safetensors', '.gguf')) or
            any(k in name for k in ('/weights/', '/Qwen4-35B-A3B-', '/.config/', '/.cache/'))):
        raise Forbidden()


def negative_controls():
    samples = [('open', ('/dev/dri/renderD128', None, os.O_RDONLY)),
               ('open', ('/example/model.gguf', None, os.O_RDONLY)),
               ('open', ('fixture', None, os.O_CREAT)), ('subprocess.Popen', ()),
               ('fcntl.flock', ()), ('socket.__new__', ())]
    for event, args in samples:
        try:
            audit(event, args)
        except Forbidden:
            continue
        raise AssertionError()
    return len(samples)


def check():
    controls = negative_controls()
    prior = events
    sys.addaudithook(audit)
    output, errors = io.StringIO(), io.StringIO()
    start = time.monotonic()
    with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
        try:
            runpy.run_path(str(HERE/'probe.py'), run_name='__main__')
        except SystemExit as result:
            rc = result.code
        else:
            raise AssertionError()
    wall = time.monotonic()-start
    text, = output.getvalue().splitlines()
    row = json.loads(text)
    if (wall >= 5 or errors.getvalue() or row['authorized'] is not False or
        rc != row['exit'] or row['verdict'] != ('pass', 'regression', 'unavailable')[rc] or
        re.search(r'/home/|/run/user/|/dev/|PARTUUID=|systemd\.mask=|[0-9a-f]{8}-[0-9a-f]{4}-', text)):
        raise AssertionError()
    return dict(negative_controls=controls, python_open_events=events-prior,
                elapsed_ms=round(1000*wall), probe=row, exit=rc)


if __name__ == '__main__':
    sys.dont_write_bytecode = True
    try:
        report = check()
    except (Forbidden, AssertionError, ValueError, IndexError, KeyError):
        report = dict(exit=1, reason='audit_or_contract_failure')
    print(json.dumps(report, sort_keys=True))
    raise SystemExit(report['exit'])
