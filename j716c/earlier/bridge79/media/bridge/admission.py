"""Driver and safety feature admission for Apple media engines on build 58 and build 79.

Self-contained (standard library only) so a launcher candidate can carry it as bridge_gate.py.
Build 58 keeps its existing qualification: the decisions match the original kernel pin. Build 79
admits a feature only with a qualification record made by a supervised live run on that exact
release, module file and tool binary. Any change to those invalidates the record, so a rebuilt
79 or an updated tool falls back to software until requalified. Speaker protection is a global
precondition: an unlocked macaudio refuses every feature.
"""
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile

SCHEMA = 'bridge79-media-qualification/2'
MAX_RECORD = 64 * 1024
SLOT = re.compile(r'[A-Za-z0-9][A-Za-z0-9._-]{5,63}')
SHA = re.compile(r'[0-9a-f]{64}')
BOARD = b'apple,j716c'
QUALIFIED_58 = {'prores-encode', 'prores-decode', 'prores-play'}
RELEASES = {'7.3.0-1-58-ARCH': '58', '7.3.0-1-79-ARCH': '79'}
UNLOCK = '/sys/module/snd_soc_macaudio/parameters/please_blow_up_my_speakers'
RECORDS = Path.home() / '.local/share/eyelinux/media79/qualified'
FEATURES = {
    'prores-encode': {'engine': 'apple-prores',
                      'module': 'kernel/drivers/media/platform/apple/prores/apple-prores.ko'},
    'prores-decode': {'engine': 'apple-prores-decode',
                      'module': 'kernel/drivers/media/platform/apple/prores/apple-prores.ko'},
    'prores-play': {'engine': 'apple-prores-decode',
                    'module': 'kernel/drivers/media/platform/apple/prores/apple-prores.ko'},
    'ave-h264': {'engine': 'apple-ave', 'module': 'kernel/drivers/media/platform/apple/ave/apple-ave.ko'},
    'avd-decode': {'engine': 'avd', 'module': 'kernel/drivers/media/platform/apple/avd/apple-avd.ko',
                   'firmware': 'apple/avd-fw-v5-t2.bin',
                   'firmware_sha256': '585f0a54c47078cb1c8c5928d7937dbcb99391aab53cec8f712af30c15071d5f'},
    'jpeg-encode': {'engine': 'apple-jpeg', 'module': 'kernel/drivers/media/platform/apple/jpeg/apple-jpeg.ko'},
    'jpeg-decode': {'engine': 'apple-jpeg-dec',
                    'module': 'kernel/drivers/media/platform/apple/jpeg/apple-jpeg.ko'},
}


# A summary with a single generic "ok" row is not evidence of hardware use.
# Keep this contract self-contained for the offline launcher copies.
REQUIRED = {
    'prores-encode': ('encode-apple', 'encode-apple:engine-interrupts', 'stream',
                      'packets', 'quality', 'against-prores_ks', 'size-ratio'),
    'prores-decode': ('decode-apple', 'decode-apple:engine-interrupts', 'frames',
                      'against-software-decode'),
    'prores-play': ('play-apple', 'play-apple:engine-interrupts', 'decoder-selected',
                    'frames', 'against-software-decode'),
    'ave-h264': ('encode-apple', 'encode-apple:engine-interrupts', 'stream',
                 'conformance', 'quality', 'against-libx264', 'rate'),
    'avd-decode': tuple(label for c in ('h264', 'hevc', 'vp9') for label in
                        (c+':decode-apple', 'decode-apple-'+c+':engine-interrupts',
                         c+':frames', c+':bit-exact')),
    'audio-graph': ('pw-dump', 'speaker-pcm-owner', 'sense-pcm-owner', 'speaker-inputs',
                    'protect-outputs', 'sense-outputs', 'protect-stage'),
}


def complete(feature, checks):
    names = REQUIRED.get(feature)
    if not names or type(checks) is not list or len(checks) != len(names):
        return False
    for row, name in zip(checks, names):
        if type(row) is not dict or row.get('name') != name or type(row.get('ok')) is not bool:
            return False
        if name.endswith(':engine-interrupts') and (
                type(row.get('delta')) is not int or row['delta'] <= 0):
            return False
        if name.endswith('frames') and row['ok'] and (
                type(row.get('frames')) is not int or row['frames'] != (24 if feature == 'avd-decode' else 12)):
            return False
        if name == 'packets' and row['ok'] and (
                type(row.get('count')) is not int or row['count'] != 12):
            return False
    return True


def passing(feature, checks):
    return complete(feature, checks) and all(row['ok'] for row in checks)


class Decision(tuple):
    """(admit, reason). Truthy only when admitted."""
    def __new__(cls, admit, reason):
        return super().__new__(cls, (bool(admit), reason))

    def __bool__(self):
        return self[0]

    @property
    def reason(self):
        return self[1]


def sha256(path):
    with open(path, 'rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def _read(root, path):
    try:
        with (Path(root) / path.lstrip('/')).open('rb') as f:
            data = f.read(4097)
        return data if len(data)<=4096 else b''
    except FileNotFoundError:
        return None
    except OSError:
        return b''


def platform(root='/', release=None):
    release = release or os.uname().release
    compat = (_read(root, '/proc/device-tree/compatible') or b'').split(b'\0')
    return RELEASES.get(release) if BOARD in compat else None, release


def speakers_locked(root='/'):
    """An absent module is safe. A loaded module must expose a readable zero."""
    value = _read(root, UNLOCK)
    if value is None:
        try:
            (Path(root) / UNLOCK.lstrip('/')).parent.parent.stat()
        except FileNotFoundError:
            return True
        except OSError:
            return False
        return False
    return value.strip() == b'0'


def _engine_present(root, name):
    base = Path(root) / 'sys/class/video4linux'
    try:
        entries = sorted(os.listdir(base))
    except OSError:
        return False
    for entry in entries:
        try:
            if (base / entry / 'name').read_text().strip() == name:
                return True
        except OSError:
            continue
    return False


def _private_folder(path):
    st = path.lstat()
    return (path.resolve(strict=True) == path.absolute() and stat.S_ISDIR(st.st_mode)
            and st.st_uid == os.getuid() and stat.S_IMODE(st.st_mode) == 0o700)


def _unique(items):
    d = dict(items)
    if len(items) != len(d):
        raise ValueError('duplicate record field')
    return d


def _read_record(path):
    def identity(st):
        return (st.st_dev, st.st_ino, st.st_size, st.st_ctime_ns)
    st = path.lstat()
    if not (_private_folder(path.parent) and stat.S_ISREG(st.st_mode) and st.st_uid == os.getuid()
            and stat.S_IMODE(st.st_mode) == 0o600 and st.st_nlink == 1 and 0 < st.st_size <= MAX_RECORD):
        raise ValueError('expected a bounded private qualification record')
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, 'rb') as f:
        if identity(os.fstat(fd)) != identity(st):
            raise ValueError('record changed')
        data = f.read(MAX_RECORD+1)
        if (len(data) != st.st_size or identity(os.fstat(fd)) != identity(st) or
                identity(path.lstat()) != identity(st)):
            raise ValueError('record changed during verification')
    rec = json.loads(data, object_pairs_hook=_unique)
    if type(rec) is not dict:
        raise ValueError('expected record object')
    json.dumps(rec, allow_nan=False)
    return rec


def record_path(feature, release, records=None):
    return Path(records or RECORDS) / f'{feature}-{release}.json'


def check_record(feature, release, tool_sha256, root='/', records=None):
    """Validate a qualification record. Returns a Decision."""
    if (feature not in FEATURES or feature not in REQUIRED or RELEASES.get(release) != '79'
            or not isinstance(tool_sha256, str) or not SHA.fullmatch(tool_sha256)):
        return Decision(False, 'needs a supported engine and a pinned tool on build 79')
    spec = FEATURES[feature]
    path = record_path(feature, release, records)
    try:
        rec = _read_record(path)
    except (OSError, ValueError, RecursionError, OverflowError, RuntimeError):
        return Decision(False, f'no qualification record for {feature} on {release}')
    module = Path(root) / 'usr/lib/modules' / release / spec['module']
    try:
        module_sha = sha256(module)
    except OSError:
        return Decision(False, f'module for {feature} missing on {release}')
    want = {'schema': SCHEMA, 'feature': feature, 'release': release, 'board': 'j716c', 'result': 'pass',
            'module_sha256': module_sha}
    want['tool_sha256'] = tool_sha256
    if 'firmware' in spec:
        want['firmware_sha256'] = spec['firmware_sha256']
    for key, value in want.items():
        if rec.get(key) != value:
            return Decision(False, f'record field {key} does not match this system')
    if not passing(feature, rec.get('checks')):
        return Decision(False, 'record lacks the complete passing checks for this engine')
    if not isinstance(rec.get('slot'), str) or not SLOT.fullmatch(rec['slot']):
        return Decision(False, 'record was not made in a supervised slot')
    return Decision(True, f'qualified on {release} by a supervised run')


def firmware_ok(feature, root='/'):
    spec = FEATURES[feature]
    if 'firmware' not in spec:
        return True
    for d in ('usr/lib/firmware/updates', 'usr/lib/firmware'):
        path = Path(root) / d / spec['firmware']
        if path.is_file():
            try:
                return sha256(path) == spec['firmware_sha256']
            except OSError:
                return False
    return False


def admit(feature, tool_sha256=None, root='/', release=None, records=None, require_engine=True):
    """Decide whether `feature` may use its Apple engine right now. Never opens a device.

    Launchers that resolve their own device nodes pass require_engine=False, so on build 58 the
    decision equals the original pin: board and release, plus the speaker-safety precondition."""
    if feature not in FEATURES:
        return Decision(False, f'unknown feature {feature}')
    build, release = platform(root, release)
    if build is None:
        return Decision(False, 'Apple engines have not been qualified on this board and kernel.')
    if not speakers_locked(root):
        return Decision(False, 'Speaker protection parameter is not at its safe value.')
    if not firmware_ok(feature, root):
        return Decision(False, f'{feature} firmware missing or not the verified image')
    if require_engine and not _engine_present(root, FEATURES[feature]['engine']):
        return Decision(False, f'{feature} engine not registered')
    if build == '58':
        if feature in QUALIFIED_58:
            return Decision(True, 'qualified on build 58')
        return Decision(False, f'{feature} has no qualification on build 58')
    return check_record(feature, release, tool_sha256, root, records)


def write_record(feature, release, tool_sha256, checks, slot, root='/', records=None, extra=None):
    """Used by the supervised live suites only, after every check passed."""
    if (feature not in FEATURES or RELEASES.get(release) != '79' or not passing(feature, checks)
            or not isinstance(slot, str) or not SLOT.fullmatch(slot)
            or not isinstance(tool_sha256, str) or not SHA.fullmatch(tool_sha256)
            or (extra and set(extra) != {'thermal_peak_c'}) or not speakers_locked(root)):
        raise ValueError('refusing an incomplete, unpinned or unsafe qualification')
    spec = FEATURES[feature]
    rec = {'schema': SCHEMA, 'feature': feature, 'release': release, 'board': 'j716c', 'result': 'pass',
           'module_sha256': sha256(Path(root) / 'usr/lib/modules' / release / spec['module']),
           'tool_sha256': tool_sha256, 'checks': checks, 'slot': slot, **(extra or {})}
    if 'firmware' in spec:
        rec['firmware_sha256'] = spec['firmware_sha256']
    path = record_path(feature, release, records)
    data = (json.dumps(rec, indent=1, sort_keys=True, allow_nan=False)+'\n').encode()
    if len(data)>MAX_RECORD:
        raise ValueError('oversized qualification')
    path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    if not _private_folder(path.parent):
        raise ValueError('private record directory required')
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.qualification-')
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.link(tmp, path)  # never replaces an existing record
    finally:
        os.unlink(tmp)
    directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    if _read_record(path) != json.loads(data):
        raise ValueError('record readback failed')
    return path
