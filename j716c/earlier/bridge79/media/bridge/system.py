"""Read-only snapshot of the media and audio stack.

Every path goes through Root, so tests can point it at a synthetic tree. Only regular files in
sysfs, procfs, /var/lib and /usr are read, plus directory listings and stat. No /dev node is
opened, no D-Bus or PipeWire connection is made and nothing is written.
"""
from collections import Counter
import os
from pathlib import Path
import re
import time

from . import expect


class Root:
    def __init__(self, root='/', release=None, uptime=None):
        self.base = Path(root)
        self._release = release
        self._uptime = uptime

    def p(self, path):
        return self.base / str(path).lstrip('/')

    def read(self, path, limit=1 << 16):
        try:
            with open(self.p(path), 'rb') as f:
                return f.read(limit).decode('utf-8', 'replace').strip()
        except OSError:
            return None

    def link(self, path):
        try:
            return os.readlink(self.p(path))
        except OSError:
            return None

    def listdir(self, path):
        try:
            return sorted(os.listdir(self.p(path)))
        except OSError:
            return None

    def exists(self, path):
        return os.path.lexists(self.p(path))

    def release(self):
        return self._release or os.uname().release

    def uptime(self):
        if self._uptime is not None:
            return self._uptime
        return int(time.clock_gettime(time.CLOCK_BOOTTIME))


def platform(r):
    raw = r.read('/proc/device-tree/compatible')
    compat = [c for c in (raw or '').split('\0') if c]
    release = r.release()
    return {'board_ok': expect.BOARD in compat, 'release': release,
            'build': expect.RELEASES.get(release, 'other'), 'uptime_s': r.uptime()}


def engines(r):
    """V4L2 nodes by name with their bound driver. sysfs attributes only."""
    rows = []
    for entry in r.listdir('/sys/class/video4linux') or []:
        if not re.fullmatch(r'video[0-9]+', entry):
            continue
        base = f'/sys/class/video4linux/{entry}'
        name = r.read(f'{base}/name')
        driver = r.link(f'{base}/device/driver')
        rows.append({'node': entry, 'name': name, 'driver': os.path.basename(driver) if driver else None})
    names = Counter(row['name'] for row in rows)
    return {'count': len(rows), 'names': dict(sorted(names.items())),
            'drivers': sorted({f"{row['name']}={row['driver']}" for row in rows}),
            'nodes': {row['node']: row['name'] for row in rows}}


def _platform_device(r, suffix):
    for name in r.listdir('/sys/bus/platform/devices') or []:
        if name.endswith(suffix):
            return f'/sys/bus/platform/devices/{name}'
    return None


def firmware_present(r, name):
    custom = r.read('/sys/module/firmware_class/parameters/path') or ''
    dirs = ([custom] if custom else []) + list(expect.FIRMWARE_DIRS)
    for d in dirs:
        for suffix in ('', '.zst', '.xz'):
            if r.exists(f'{d}/{name}{suffix}'):
                return f'{d}/{name}{suffix}'
    return None


def avd(r):
    dev = _platform_device(r, '.avd')
    if not dev:
        return {'present': False}
    compat = [c for c in (r.read(f'{dev}/of_node/compatible') or '').split('\0') if c]
    driver = r.link(f'{dev}/driver')
    suppliers = [n for n in (r.listdir(dev) or []) if n.startswith('supplier:')]
    dart_state = None
    for s in suppliers:
        if s.endswith('.iommu'):
            dart_state = r.read(f'{dev}/{s}/supplier/power/runtime_status')
    found = firmware_present(r, expect.AVD_FIRMWARE)
    return {'present': True, 'compatible_ok': tuple(compat[:2]) == expect.AVD_COMPATIBLE,
            'bound': bool(driver), 'driver': os.path.basename(driver) if driver else None,
            'firmware': expect.AVD_FIRMWARE, 'firmware_present': bool(found),
            'runtime_status': r.read(f'{dev}/power/runtime_status'),
            'dart_supplier_status': dart_state,
            'waiting_for_supplier': r.read(f'{dev}/waiting_for_supplier')}


def sound_cards(r):
    cards = {}
    for entry in r.listdir('/sys/class/sound') or []:
        if re.fullmatch(r'card[0-9]+', entry):
            ident = r.read(f'/sys/class/sound/{entry}/id')
            dev = r.link(f'/sys/class/sound/{entry}/device')
            cards[ident] = os.path.basename(dev) if dev else None
    pcms = {}
    for line in (r.read('/proc/asound/pcm') or '').splitlines():
        m = re.match(r'(\d+-\d+): .*?((?:: (?:playback|capture) \d+ ?)+)$', line.strip())
        if m:
            pcms[m.group(1)] = sorted(set(re.findall(r'(playback|capture)', m.group(2))))
    return {'cards': dict(sorted(cards.items())), 'pcms': dict(sorted(pcms.items()))}


def _binding(text):
    out = {}
    for line in (text or '').splitlines():
        if '=' in line:
            k, v = line.split('=', 1)
            out[k.strip()] = v.strip()
    return out


def processes(r):
    """Command lines of speaker and audio service processes, reduced to the program name."""
    seen = Counter()
    for pid in r.listdir('/proc') or []:
        if not pid.isdigit():
            continue
        raw = r.read(f'/proc/{pid}/cmdline', 4096)
        if not raw:
            continue
        argv = raw.split('\0')
        prog = argv[0]
        if prog == expect.SUPERVISOR:
            card = argv[argv.index('--card') + 1] if '--card' in argv[:-1] else None
            seen[f'speakerguardd:{card}'] += 1
        elif prog.endswith('/speakerguardd-session') or (len(argv) > 2 and argv[2].endswith('/speakerguardd-session')):
            seen['speakerguardd-session'] += 1
        elif os.path.basename(prog) in ('pipewire', 'wireplumber', 'pipewire-pulse'):
            seen[os.path.basename(prog)] += 1
    return dict(sorted(seen.items()))


def speaker_safety(r):
    unlock = r.read(expect.UNLOCK_PARAM)
    bind = _binding(r.read(expect.SELFCHECK))
    procs = processes(r)
    return {'macaudio_loaded': r.exists('/sys/module/snd_soc_macaudio'),
            'unlock_param': unlock,
            'selfcheck': {k: bind.get(k) for k in ('result', 'board', 'kernel', 'card', 'amps', 'sense',
                                                   'family', 'key', 'method')},
            'selfcheck_readable': bool(bind),
            'supervisor': procs.get(f'speakerguardd:{expect.SPEAKER_CARD}', 0),
            'session_helper': procs.get('speakerguardd-session', 0),
            'pipewire': procs.get('pipewire', 0), 'wireplumber': procs.get('wireplumber', 0)}


def packages(r, names=expect.PACKAGE_REPORT):
    """Installed versions from the local pacman database (desc files only)."""
    out = {}
    base = '/var/lib/pacman/local'
    wanted = set(names)
    for entry in r.listdir(base) or []:
        m = re.fullmatch(r'(.+)-([^-]+-[^-]+)', entry)
        if m and m.group(1) in wanted:
            out[m.group(1)] = m.group(2)
    return dict(sorted(out.items()))


def apple_routes(r):
    """Whether the installed Apple ProRes launchers still carry the build 58 kernel pin."""
    import zipfile
    home = Path(os.path.expanduser('~'))
    out = {}
    for tool in ('eyelinux-studio', 'eyelinux-play', 'eyelinux-shots'):
        path = r.p(home / '.local/bin' / tool) if r.base != Path('/') else home / '.local/bin' / tool
        try:
            with zipfile.ZipFile(path) as z:
                pinned = any(b"!= '7.3.0-1-58-ARCH'" in z.read(n) or b"=='7.3.0-1-58-ARCH'" in z.read(n)
                             for n in z.namelist() if n.endswith('.py'))
            out[tool] = 'pinned-58' if pinned else 'unpinned'
        except (OSError, zipfile.BadZipFile, KeyError):
            out[tool] = 'absent'
    apr = r.p(home / '.local/bin/eyelinux-ffmpeg-apr') if r.base != Path('/') else home / '.local/bin/eyelinux-ffmpeg-apr'
    out['apr_binary'] = 'present' if os.path.isfile(apr) else 'absent'
    return out


def collect(r):
    return {'platform': platform(r), 'engines': engines(r), 'avd': avd(r), 'audio': sound_cards(r),
            'speaker_safety': speaker_safety(r), 'packages': packages(r), 'routes': apple_routes(r)}
