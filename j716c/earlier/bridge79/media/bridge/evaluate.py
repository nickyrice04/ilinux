"""Turn a snapshot into findings. Regressions fail; pending and unavailable defer; known gaps pass."""
from collections import Counter
import subprocess as sp

from . import expect

UNTESTED = [
    'ProRes encode and decode on 79 (Apple engine never driven on 79)',
    'AVE H.264 encode (no qualified userspace route on 58 or 79)',
    'JPEG engines (no consumer; 79 decode nodes inferred, not opened)',
    'AVD decode (unbound on both builds without avd-fw)',
    'scaler/CSC engines (no consumer)',
    'speaker playback, headphone jack, microphones, HDMI/DP and Bluetooth audio (no playback or capture)',
    'camera capture (node presence only)',
]
FAULT_EVENTS = ('fault.dart', 'fault.kernel', 'error.media', 'error.audio', 'fault.audio-thermal',
                'speaker.unlocked', 'gate.not-starting', 'gate.dual', 'selfcheck.failed', 'ave.refused')


def vercmp(a, b, runner=sp.run):
    """pacman's own comparison. Returns -1, 0, 1, or None when unavailable."""
    try:
        out = runner(['/usr/bin/vercmp', a, b], capture_output=True, text=True, timeout=2,
                     stdin=sp.DEVNULL, env={'PATH': '/usr/bin', 'LC_ALL': 'C'})
        v = int(out.stdout.strip())
        return (v > 0) - (v < 0)
    except (OSError, ValueError, sp.TimeoutExpired):
        return None


class Findings:
    def __init__(self):
        self.regressions, self.pending, self.known, self.attention, self.unavailable = [], [], [], [], []

    def as_dict(self):
        return {'regressions': self.regressions, 'pending': self.pending, 'unavailable': self.unavailable,
                'known': self.known, 'attention': self.attention}


def engines(snap, f, build):
    names = Counter(snap['engines']['names'])
    for name, want in expect.ENGINES.items():
        if names.get(name, 0) < want:
            f.regressions.append(f'engine missing: {name} ({names.get(name, 0)} of {want})')
    for pair in snap['engines']['drivers']:
        name, driver = pair.split('=', 1)
        if name in expect.DRIVER_OF and driver != expect.DRIVER_OF[name]:
            f.regressions.append(f'engine {name} bound to {driver}, expected {expect.DRIVER_OF[name]}')
    new = expect.NEW_ON.get(build, Counter())
    for name, want in new.items():
        have = names.get(name, 0)
        (f.known if have == want else f.attention).append(
            f'79 adds {name}: {have} of {want} expected (aurora-silicon/linux#6225)')
    allowed = set(expect.ENGINES) | set(new)
    for name in sorted(set(names) - allowed):
        if name == expect.AVD_NODE:
            f.attention.append('AVD registered a decoder node: hardware decode is untested here')
        else:
            f.attention.append(f'unexpected V4L2 node name: {name}')


def avd(snap, f):
    a = snap['avd']
    if not a.get('present'):
        f.regressions.append('AVD platform device missing from the device tree')
        return
    if not a['compatible_ok']:
        f.regressions.append('AVD compatible changed; the firmware choice needs review')
    if a['bound']:
        f.attention.append(f"AVD bound to {a['driver']}: decoder untested, run live suite avd")
    elif a['firmware_present']:
        f.regressions.append(f"{a['firmware']} is present but AVD did not bind")
    else:
        f.known.append(f"AVD unbound: {a['firmware']} absent (avd-fw not installed); DART supplier "
                       f"{a.get('dart_supplier_status')}")


def audio(snap, f):
    cards = snap['audio']['cards']
    for card in (expect.SPEAKER_CARD, expect.MIC_CARD):
        if card not in cards:
            f.regressions.append(f'sound card missing: {card}')
    pcms = {k: set(v) for k, v in snap['audio']['pcms'].items()}
    for dev, dirs in expect.PCMS.items():
        if not dirs <= pcms.get(dev, set()):
            f.regressions.append(f'PCM {dev} lacks {sorted(dirs - pcms.get(dev, set()))}')
    for dev in sorted(set(pcms) - set(expect.PCMS)):
        f.attention.append(f'new PCM {dev} {sorted(pcms[dev])}')


def speakers(snap, f, release, uptime):
    s = snap['speaker_safety']
    if not s['macaudio_loaded']:
        f.regressions.append('SAFETY: snd_soc_macaudio not loaded')
    if s['unlock_param'] != '0':
        f.regressions.append(f"SAFETY: please_blow_up_my_speakers is {s['unlock_param']!r}, must be '0'")
    if not s['selfcheck_readable']:
        f.unavailable.append('speaker self-check record unreadable')
        return
    rec = s['selfcheck']
    for key, want in expect.SELFCHECK_FIELDS.items():
        if key != 'result' and rec.get(key) != want:
            f.regressions.append(f'SAFETY: self-check {key}={rec.get(key)!r}, expected {want!r}')
    current = rec.get('kernel') == release
    if current and rec.get('result') != 'pass':
        f.regressions.append(f"SAFETY: self-check for this release is {rec.get('result')!r}")
    elif not current:
        msg = 'no passing speaker self-check for this release yet (speakers stay on the kernel limit)'
        (f.pending if uptime < expect.SELFCHECK_GRACE_S else f.regressions).append(msg)
    sup = s['supervisor']
    if sup > 1:
        f.regressions.append(f'SAFETY: {sup} speaker supervisors for one card')
    elif sup == 0:
        msg = 'speakerguardd supervisor not running (speakers held at the kernel limit)'
        (f.regressions if current and uptime >= expect.SELFCHECK_GRACE_S else f.pending).append(msg)
    if not (s['pipewire'] and s['wireplumber']):
        f.pending.append('desktop audio session not running')


def packages(snap, f, cmp=vercmp):
    pk = snap['packages']
    for name, floor in expect.PACKAGE_FLOORS.items():
        have = pk.get(name)
        if have is None:
            f.regressions.append(f'package missing: {name}')
            continue
        order = cmp(have, floor)
        if order is None:
            f.unavailable.append('vercmp unavailable')
        elif order < 0:
            f.regressions.append(f'{name} {have} below {floor} required by linux-aurora 79')
    if expect.AVD_FW_PACKAGE[0] not in pk:
        f.known.append('package avd-fw not installed (linux-aurora depends on avd-fw>=0.1.aurora4)')


def routes(snap, f, build):
    r = snap['routes']
    pinned = sorted(k for k, v in r.items() if v == 'pinned-58')
    if build == '79' and pinned:
        f.known.append('Apple ProRes routes pinned to 58, software fallback on 79: ' + ', '.join(pinned))
    if r.get('apr_binary') != 'present':
        f.attention.append('private APR FFmpeg absent')


def journal(summary, f, build):
    if summary is None:
        f.attention.append('journal unavailable; kernel events not checked')
        return
    ev = summary['events']
    for key, n in ev.items():
        cls = key.split(':', 1)[0]
        if cls in FAULT_EVENTS:
            f.regressions.append(f'journal: {key} x{n}')
    if ev.get('sync-pending.avd:pmc-soc-vmax'):
        f.attention.append('pmc-soc-vmax sync_state waits on the unbound AVD: media rail floor state '
                           'unmeasured (check genpd summary as root on the trial)')
    for need in ('prores.up', 'jpeg.up', 'scaler.up', 'cs42l84.up', 'admac.up'):
        if not ev.get(need):
            f.attention.append(f'journal lacks {need} (rotated or changed message)')


def verdict(f):
    if f.regressions:
        return 'regression', 1
    if f.unavailable or f.pending:
        return ('pending' if f.pending else 'unavailable'), 2
    return 'pass', 0
