"""Read-only consumer of the paired graphics smoke evidence, no graphics imports."""
import datetime as dt
import hashlib
import json
import math
import os
from pathlib import Path
import re
import stat
import time

import bindings as b
from bindings import need
from shape import scope_receipt

HERE = Path(__file__).resolve().parent
GFX = HERE.parents[1]/'graphics'
RUNS = GFX/'evidence/runs'
USERSPACE = '9d099892795e1e80'
VKQUAL = '4e179301038b8e9dde4d942e935a9b0fd31d268a25f73f18a44df75cb44fb73c'
INDEX = {'sys': Path('/usr/share/vulkan/icd.d/asahi_icd.aarch64.json'),
         'd14': GFX/'lab/profiles/d14_icd.json'}
LIB = {'sys': '/usr/lib/libvulkan_asahi.so',
       'd14': '~/.local/share/eyelinux/parity-vulkan-53d0ae50e04/libvulkan_asahi.so'}
SO = {'sys': b.HOST[LIB['sys']], 'd14': b.SO}
MESA = {'sys': 'd1c183b2c39', 'd14': '53d0ae50e04'}
VERSION = {'sys': '26.3.0', 'd14': '27.0.0'}
KERNEL = {58: b.PREVIOUS, 79: b.TRIAL}
SCENES = ('compute_chain', 'burst', 'cross_queue', 'timestamps',
          'render_rects', 'partial_render', 'msaa', 'copies', 'indirect')
PAIR_NAME = r'-s2-d14-\d{8}-\d{6}'


def sha(data):
    return hashlib.sha256(data).hexdigest()


def decode(data):
    def unique(mapping):
        obj = dict(mapping)
        need(len(mapping) == len(obj), 'duplicate_field')
        return obj
    def invalid(_):
        raise b.Mismatch('invalid_json_number')
    def number(x):
        n = float(x)
        need(math.isfinite(n), 'invalid_json_number')
        return n
    value = json.loads(data.decode('utf-8'), object_pairs_hook=unique, parse_float=number,
                       parse_constant=invalid)
    need(type(value) is dict, 'bad_json_object')
    return value


def read(path, *, current=False, locked=False):
    """Bounded, unchanged owner-only regular inputs in the expected trees."""
    need(path.resolve(strict=True) == path, 'noncanonical_evidence')
    fd = os.open(path, os.O_PATH | os.O_NOFOLLOW | os.O_CLOEXEC)
    try:
        st = os.fstat(fd)
        need(stat.S_ISREG(st.st_mode) and st.st_uid == 1000 and st.st_nlink == 1 and
             not st.st_mode & 0o022 and 0 < st.st_size <= 131072, 'evidence_type')
        if locked:
            need(stat.S_IMODE(st.st_mode) == 0o400, 'unsealed_evidence')
        if current:
            # The graphics receipt intentionally carries no persistent boot identifier.
            # Require both creation metadata and the run's own timestamp in this boot.
            now = time.time()
            start = now - time.clock_gettime(time.CLOCK_BOOTTIME)
            need(start <= st.st_mtime <= now + 1 and start <= st.st_ctime <= now + 1, 'different_boot')
        with open(f'/proc/self/fd/{fd}', 'rb') as f:
            data = f.read(131073)
        observed = path.lstat()
        need(st.st_size == len(data) and st.st_dev == observed.st_dev and
             st.st_ino == observed.st_ino and st.st_ctime_ns == observed.st_ctime_ns, 'changed_evidence')
        return decode(data), sha(data)
    finally:
        os.close(fd)


def identities():
    """Match the userspace of S2 and the installed private manifest without executing either."""
    pins, _ = read(GFX/'pins.json')
    files = pins['userspace']['files']
    need(sha(json.dumps(files, sort_keys=True).encode())[:16] == USERSPACE, 'graphics_stack')
    for name, digest in files.items():
        b.system(name, digest, 'graphics_stack')
    b.pinned(GFX/'bin/vkqual', VKQUAL, 'graphics_tool')
    manifest, key = read(INDEX['d14'])
    expected = decode(b.pinned(b.PRIVATE/'asahi.json', b.ICD, 'd14_manifest', mode=0o400, data=True))
    need(manifest == expected, 'different_d14_index')
    return {'d14': key, 'sys': b.HOST[str(INDEX['sys'])]}


def clean_status(receipt):
    need(receipt['status'] == 'pass' and type(receipt['exit']) is int and receipt['exit'] == 0
         and receipt['problems'] == [] and receipt['guard']['ok'] is True
         and receipt['guard']['problems'] == [], 's2_status')
    guard = receipt['safety']
    need(guard['trial_status'] == 'ok' and type(guard['kernel_new_lines']) is int
         and guard['kernel_new_lines'] == 0, 's2_safety')
    for field in ('C_start', 'C_max', 'wall_s'):
        need(type(guard[field]) in (int, float) and math.isfinite(guard[field]), 's2_meter')
    need(0 < guard['C_start'] < 60 and guard['C_start'] <= guard['C_max'] < 75
         and 0 < guard['wall_s'] <= 60, 's2_bounds')


def receipt(row, case, run, build, icds, reference=None):
    need(row['schema'] == 'bridge79.s2.receipt/1' and row['case'] == 'S2-'+case and
         row['run'] == run and row['build'] == str(build) and row['kernel_release'] == KERNEL[build]
         and row['userspace_fingerprint'] == USERSPACE, 's2_run')
    clean_status(row)
    driver = row['driver']
    version = f"Mesa {VERSION[case]}-devel (git-{MESA[case][:10]}), Borealis, derived from Honeykrisp"
    need(driver['id'] == case and driver['mesa'] == MESA[case] and
         driver['so_path'] == LIB[case] and driver['so_sha256'] == SO[case]
         and driver['icd_sha256'] == icds[case] and driver['device'] == 'Apple M5 Max (G17C B1)'
         and driver['driver_info'] == version and driver['mapped'] is True
         and driver['other_vulkan_drivers_mapped'] == [], 's2_driver')
    workload = row['workload']
    index_name = str(INDEX[case]).replace(str(b.HOME)+'/', '~/')
    need(workload['tool_sha256'] == VKQUAL and workload['applications'] == []
         and workload['layers'] == [] and workload['env'] == {'VK_DRIVER_FILES': index_name}
         and workload['argv'] == ['nice', '-n', '10', 'vkqual', '--size', 'smoke',
                                   '--timeout-ms', '5000'], 's2_invocation')
    scenes = row['scenes']
    need(set(scenes) == set(SCENES), 's2_scene_set')
    hashes = {}
    for k, value in scenes.items():
        need(value['status'] == 'pass' and value['first_bad'] == '', 's2_scene')
        h = hashes[k] = value['hash']
        need(h is None if k == 'timestamps' else type(h) is str and re.fullmatch('[0-9a-f]{16}', h),
             's2_scene_digest')
    ref = row['reference']
    if build == 79 or ref is not None:
        # S2-sys may already have a newer system smoke/full reference. We also
        # require *every* hash to match the specific paired baseline below.
        stamp = '58'+PAIR_NAME if case == 'd14' else r'58-(?:s2-d14|smoke|full)-\d{8}-\d{6}'
        need(isinstance(ref, dict) and ref['match'] is True and ref['mismatches'] == [] and ref['build'] == '58'
             and ref['run'] != run
             and re.fullmatch(stamp, ref['run']), 's2_reference')
    if build == 79:
        need(reference and (case == 'sys' or ref['run'] == reference['run']) and reference['hashes'][case] == hashes,
             's2_not_matched_to_58')
    return hashes


def pointer_path(build):
    return RUNS/f'LATEST-s2d14-{build}.json'


def paired(build, pointer, icds, *, prior=False, reference=None):
    """Both cases must pass. Only historical checks and the 58 reference accept a prior boot."""
    need(build in KERNEL, 's2_kernel')
    canonical = pointer_path(build)
    need(Path(pointer).absolute() == canonical, 's2_pointer_location')
    index, pointer_sha = read(canonical, current=not prior)
    run = index['run']
    need(index['schema'] == 'bridge79.pointer/1' and index['status'] == 'pass'
         and re.fullmatch(str(build)+PAIR_NAME, run), 's2_pointer')
    directory = RUNS/run
    need(not any(p.name > run for p in RUNS.glob(str(build)+'-s2-d14-*')
                 if re.fullmatch(str(build)+PAIR_NAME, p.name)),
         's2_newer_attempt')
    receipt_path = directory/'S2-d14/receipt.json'
    need(index['receipt'] in (str(receipt_path), str(receipt_path.relative_to(b.ROOT/'summit'))),
         's2_pointer_target')
    finished = dt.datetime.fromisoformat(index['finished']).timestamp()
    if not prior:
        now = time.time()
        need(now - time.clock_gettime(time.CLOCK_BOOTTIME) <= finished <= now + 1, 's2_not_current')
    verdict, verdict_sha = read(directory/'verdict.json', current=not prior)
    need(verdict['release'] == KERNEL[build] and verdict['gpu'] is True and
         verdict['userspace'] == USERSPACE and verdict['subset'] == 's2-d14'
         and verdict['schema'] == 1 and verdict['build'] == str(build)
         and verdict['tool'] == 'bridge79/graphics/qual.py' and verdict['finished'] == index['finished']
         and verdict['status_by_step'] == dict.fromkeys(('S0','S2-sys','S2-d14','S7'), 'pass')
         and verdict['steps'] == verdict['passed'] == 4
         and verdict['verdict'] == 'pass' and type(verdict['exit']) is int and verdict['exit'] == 0,
         's2_verdict')
    scope_receipt.verify(verdict, run)
    hashes, receipts = {}, {}
    for case in ('sys', 'd14'):
        row, digest = read(directory/('S2-'+case)/'receipt.json', current=not prior)
        hashes[case] = receipt(row, case, run, build, icds, reference)
        step = verdict['step_results']['S2-'+case]
        need(all(step[k] == row[k] for k in ('driver','workload','reference','scenes','problems','exit','status'))
             and step['hashes'] == hashes[case], 's2_receipt_verdict_disagreement')
        receipts[case] = digest
    need(receipts['d14'] == index['receipt_sha256'], 's2_pointer_digest')
    need(read(canonical, current=not prior)[1] == pointer_sha, 's2_pointer_changed')
    return dict(run=run, pointer=pointer_sha, verdict=verdict_sha, receipts=receipts, hashes=hashes)
