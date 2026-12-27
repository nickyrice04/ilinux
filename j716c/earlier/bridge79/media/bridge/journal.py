"""Classify media and audio events from the system journal. Read-only; never prints boot IDs.

Lines are reduced to event classes with counts. Hex addresses, user IDs and free text are not
kept, so the output is safe to store as evidence.
"""
from collections import Counter
import json
import re
import subprocess as sp

JOURNALCTL = '/usr/bin/journalctl'
ENV = {'PATH': '/usr/bin', 'LC_ALL': 'C', 'SYSTEMD_PAGER': 'cat', 'SYSTEMD_COLORS': '0'}
IDENTIFIERS = ('speakerguardd-gate', 'speakerguardd-selfcheck', 'wireplumber')
MEDIA = r'(?:apple-prores|apple-ave|apple-jpeg|apple-scaler|apple-isp|avd)'
AUDIO = r'(?:snd-soc-macaudio|macaudio|tas2764|sn012776|cs42l84|apple-mca|apple-admac|aop_audio|apple_aop|snd-soc-aop)'

# (class, pattern). The first match wins, so specific rows precede generic ones.
KERNEL = [
    ('linux.version', r'^Linux version (\S+)'),
    ('avd.firmware-missing', r'^avd \S+: Direct firmware load for apple/avd-fw-\S+ failed'),
    ('avd.probe-failed', r'^avd \S+: probe with driver avd failed'),
    ('avd.message', r'^avd \S+: '),
    ('sync-pending.avd', r'^(?P<who>\S+ \S+): sync_state\(\) pending due to \S+\.avd$'),
    ('prores.up', r'^apple-prores \S+: ProRes codec'),
    ('ave.firmware', r'^apple-ave \S+: firmware build (?P<who>\S+)'),
    ('ave.refused', r'^apple-ave \S+: encoding refused'),
    ('jpeg.up', r'^apple-jpeg \S+: JPEG encoder'),
    ('scaler.up', r'^apple-scaler \S+: MSR\d+: job path up'),
    ('cs42l84.up', r'^cs42l84 \S+: Cirrus Logic CS42L84'),
    ('admac.up', r'^apple-admac \S+: Audio DMA Controller'),
    ('speaker.granted', r'^snd-soc-macaudio \S+: Speaker protection granted'),
    ('speaker.withdrawn', r'^snd-soc-macaudio \S+: Speaker protection withdrawn'),
    ('speaker.safe-corner', r'^snd-soc-macaudio \S+: No crossover declared: tweeter high-pass stays at the safe corner'),
    ('speaker.unlocked', r'(?i)please_blow_up_my_speakers|speaker.*(?:unlock|volume limit) (?:disabled|bypass)'),
    ('fault.dart', r'(?i)\bdart\b.*\b(?:fault|error)\b|\biommu\b.*\bfault\b'),
    ('fault.audio-thermal', r'(?i)^' + AUDIO + r'\b.*(?:over-?temp|over-?current|thermal shutdown|brown-?out)'),
    ('error.media', r'(?i)^' + MEDIA + r' \S+: .*\b(?:error|fail(?:ed|ure)?|timeout|timed out|hang|recover|wedge)\b'),
    ('error.audio', r'(?i)^' + AUDIO + r' \S+: .*\b(?:error|fail(?:ed|ure)?|timeout|timed out|xrun|underrun)\b'),
    ('fault.kernel', r'(?i)^(?:Unable to handle kernel|Internal error:|BUG:|WARNING: CPU:|Kernel panic|rcu: INFO: rcu_\w+ detected stalls)'),
]
USER = [
    ('gate.v2', 'speakerguardd-gate', r'^starting: \S+ \(\S+\) is gated for v2 and the kernel has the v2 interface'),
    ('gate.dual', 'speakerguardd-gate', r'^starting: .*serves both interfaces'),
    ('gate.not-starting', 'speakerguardd-gate', r'^not starting: '),
    ('selfcheck.passed', 'speakerguardd-selfcheck', r'^passed on \S+ \((?P<who>[^,]+), '),
    ('selfcheck.deferred', 'speakerguardd-selfcheck', r'^(?:no passing self-check|the switch test was deferred)'),
    ('selfcheck.failed', 'speakerguardd-selfcheck', r'(?i)^(?:failed|refus|wiring mismatch|error)'),
    ('wp.m2m-disabled', 'wireplumber', r'V4L2 device v4l2_device\.platform-\S+?\.(?P<who>[a-z-]+) disabled'),
]
_KERNEL = [(c, re.compile(p)) for c, p in KERNEL]
_USER = [(c, i, re.compile(p)) for c, i, p in USER]
SAFETY = ('speaker.unlocked', 'fault.audio-thermal', 'selfcheck.failed', 'gate.not-starting')
FAULTS = ('fault.dart', 'fault.kernel', 'error.media', 'error.audio', 'fault.audio-thermal')


def classify(entries):
    """entries: iterable of (identifier, transport, message). Returns {class: count} and details."""
    counts, detail = Counter(), {}
    for ident, transport, msg in entries:
        msg = (msg or '').strip()
        if transport == 'kernel':
            for cls, rx in _KERNEL:
                m = rx.search(msg)
                if m:
                    if cls == 'linux.version':
                        detail['release'] = m.group(1)
                        break
                    who = m.groupdict().get('who')
                    if who and cls == 'sync-pending.avd':  # keep the provider kind, drop addresses
                        parts = who.split()
                        who = parts[1] if parts[0] == 'genpd_provider' else parts[0]
                    key = f'{cls}:{who}' if who else cls
                    counts[key] += 1
                    break
        else:
            if msg.startswith(f'{ident}: '):  # the speaker tools prefix their own name
                msg = msg[len(ident) + 2:]
            for cls, want, rx in _USER:
                if ident == want:
                    m = rx.search(msg)
                    if m:
                        who = m.groupdict().get('who')
                        counts[f'{cls}:{who}' if who else cls] += 1
                        break
    return dict(sorted(counts.items())), detail


def _decode(value):
    if isinstance(value, list):  # journald exports binary-safe messages as byte arrays
        try:
            return bytes(value).decode('utf-8', 'replace')
        except (TypeError, ValueError):
            return ''
    return value if isinstance(value, str) else ''


def read_boot(boot='0', timeout=4.0, runner=sp.run):
    """Entries for one boot offset ('0', '-1', ...). Returns None when the journal is unavailable."""
    if not re.fullmatch(r'0|-[0-9]{1,4}', str(boot)):
        raise ValueError('boot must be an offset such as 0 or -1')
    matches = ['_TRANSPORT=kernel']
    for ident in IDENTIFIERS:
        matches += ['+', f'SYSLOG_IDENTIFIER={ident}']
    try:
        out = runner([JOURNALCTL, '-b', str(boot), '-o', 'json', '-q', '--no-pager',
                      '--output-fields=MESSAGE,SYSLOG_IDENTIFIER,_TRANSPORT', *matches],
                     stdin=sp.DEVNULL, capture_output=True, timeout=timeout, env=ENV)
    except (OSError, sp.TimeoutExpired):
        return None
    if out.returncode != 0:
        return None
    entries = []
    for line in out.stdout.splitlines():
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        entries.append((_decode(rec.get('SYSLOG_IDENTIFIER')), _decode(rec.get('_TRANSPORT')),
                        _decode(rec.get('MESSAGE'))))
    return entries


def list_boots(timeout=4.0, runner=sp.run):
    """Boot offsets, oldest first. Boot IDs are dropped."""
    try:
        out = runner([JOURNALCTL, '--list-boots', '-o', 'json', '-q', '--no-pager'], stdin=sp.DEVNULL,
                     capture_output=True, timeout=timeout, env=ENV)
        rows = json.loads(out.stdout or b'[]') if out.returncode == 0 else []
    except (OSError, sp.TimeoutExpired, ValueError):
        return []
    return sorted(int(row['index']) for row in rows if isinstance(row, dict) and 'index' in row)


def boot_summary(boot, **kw):
    entries = read_boot(boot, **kw)
    if entries is None:
        return None
    counts, detail = classify(entries)
    return {'offset': int(boot), 'release': detail.get('release'), 'events': counts}
