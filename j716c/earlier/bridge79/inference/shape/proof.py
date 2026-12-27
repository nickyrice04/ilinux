"""Tie exact S2 evidence and 58 software identity to one synthetic run on the same boot."""
import contextlib
import json
import math
import os
from pathlib import Path
import stat

import bindings as b
from bindings import need
from shape import check, limits, s2, watch

HERE = Path(__file__).resolve().parent
EVIDENCE = HERE/'evidence'
POLICY = [HERE/s for s in ('__init__.py', 'trial.py', 'watch.py', 'proof.py', 's2.py', 'scope_receipt.py', 'check.py', 'limits.py',
                           'runner.c', 'reference.h', 'qwen_packed.comp')]
POLICY += [HERE.parent/s for s in ('bindings.py', 'candidate.py', 'probe.py', 'reviewed_mlx.py')]
POLICY += [s2.GFX/'tools/b79evidence.py', s2.GFX/'tools/b79limits.py', s2.GFX/'qual.py']


def encode(obj):
    return (json.dumps(obj, sort_keys=True, allow_nan=False, separators=(',', ':'))+'\n').encode()


def policy():
    # A launcher or guard change invalidates the cross-kernel comparison. The
    # empty list of future supervised approvals lives outside the measured code.
    files = {}
    for p in POLICY:
        need(p.resolve(strict=True) == p, 'guard_source_path')
        st = p.lstat()
        need(st.st_uid == 1000 and stat.S_ISREG(st.st_mode) and st.st_nlink == 1
             and not st.st_mode & 0o022 and 0 < st.st_size <= 262144, 'guard_source')
        files[p.name] = s2.sha(p.read_bytes())
    return s2.sha(encode(files))


def expected(build, pair, reference):
    need(build in (58, 79) and (reference is None) == (build == 58), 'proof_reference')
    return dict(schema='bridge79.inference.packed/1', build=build, kernel=s2.KERNEL[build],
                scope='synthetic_only', authorized=False, stack=b.STACK, policy=policy(),
                resource_limits=limits.policy(),
                binary_sha256=check.BINARY, spirv_sha256=check.SPIRV,
                driver=b.SO, manifest=b.ICD, plan=b.PLAN_SHA,
                s2=pair, reference_58=reference,
                result=dict(check.GOOD, engine='d14'), kernel_new_lines=0,
                verdict='pass', exit=0)


def number(x):
    need(type(x) in (int, float) and math.isfinite(x), 'invalid_reading')
    return x


def verify(document, build, pair, reference):
    static = expected(build, pair, reference)
    dynamic = {'started_uptime_s', 'finished_uptime_s', 'meter', 'busy_ms_s'}
    need(set(document) == set(static) | dynamic and
         encode({k:document[k] for k in static}) == encode(static), 'packed_proof_mismatch')
    start = number(document['started_uptime_s'])
    end = number(document['finished_uptime_s'])
    need(0 < start < end and 1 < end-start <= watch.MAX_WALL and
         (build == 58 or watch.FIRST_TRIAL <= start and end < watch.LAST_TRIAL), 'invalid_time_window')
    need(0 <= number(document['busy_ms_s']) < 40, 'invalid_load')
    m = document['meter']
    need(set(m) == {'samples', 'start_c', 'max_c', 'start_w', 'max_w', 'max_battery_c'} and
         type(m['samples']) is int and 12 <= m['samples'] < 1000 and
         0 < number(m['start_c']) < 60 and m['start_c'] <= number(m['max_c']) < 70 and
         0 < number(m['start_w']) < 75 and m['start_w'] <= number(m['max_w']) < 165 and
         0 < number(m['max_battery_c']) < 41, 'invalid_meter')
    return document


def receipt_path(pair):
    return EVIDENCE/(pair['run']+'.json')


def previous(pair):
    path = receipt_path(pair)
    doc, digest = s2.read(path, locked=True)
    verify(doc, 58, pair, None)
    return digest


def inputs(build, pointer, reference, *, live):
    icds = s2.identities()
    baseline = digest = None
    if build == 79:
        baseline = s2.paired(58, s2.pointer_path(58), icds, prior=True)
        path = receipt_path(baseline)
        if reference is not None:
            need(Path(reference).absolute() == path, 'expected_58_reference')
        digest = previous(baseline)
    else:
        need(reference is None, 'unexpected_reference')
    pair = s2.paired(build, pointer, icds, prior=not live, reference=baseline)
    return pair, digest


def recorded(build, *, current):
    """Verify complete receipts after a trial. Historical reads cannot grant access."""
    if current:
        need(os.uname().release == s2.KERNEL[build], 'wrong_live_kernel')
    pair, ref = inputs(build, s2.pointer_path(build), None, live=current)
    doc, digest = s2.read(receipt_path(pair), locked=True, current=current)
    return verify(doc, build, pair, ref), digest


@contextlib.contextmanager
def reserve(pair):
    """Consume one slot per S2 run. A failed or interrupted dispatch remains spent."""
    path = receipt_path(pair)
    EVIDENCE.mkdir(mode=0o700, exist_ok=True)
    b.directory(EVIDENCE, 0o700, 'evidence_directory')
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_CLOEXEC | os.O_NOFOLLOW, 0o400)
    with os.fdopen(fd, 'wb') as out:
        os.fsync(out.fileno())
        directory = os.open(EVIDENCE, os.O_DIRECTORY | os.O_RDONLY | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
        try:
            yield out
        except BaseException:
            if not out.tell():
                out.write(encode(dict(schema='bridge79.inference.aborted/1', authorized=False, exit=5)))
                out.flush()
                os.fsync(out.fileno())
            raise


def commit(out, path, document):
    data = encode(document)
    need(out.tell() == 0 and out.write(data) == len(data), 'receipt_write')
    out.flush()
    os.fsync(out.fileno())
    receipt, digest = s2.read(path, locked=True, current=True)
    need(os.path.samestat(os.fstat(out.fileno()), path.lstat()) and
         digest == s2.sha(data) and receipt == document, 'receipt_readback')
    return digest
