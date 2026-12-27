#!/usr/bin/python3 -IB
"""Offline AVD userspace candidate for the J716c (build 58/79). JSON on stdout.

  pins draft|verify|inspect|stage
                                the signed libva-v4l2-request-avd package and the private driver copy
  fixtures write|check          copy the webapps clips, index them with the make_extra.sh clips
  refs build|verify             software reference frames for fixtures/ (bubblewrap, no devices)
  vectors write|check           public 10-bit HEVC/VP9/AV1 conformance vectors: pins, headers, references
  players plan|run              real FFmpeg, mpv and GStreamer software-path checks and negative controls
  route plan                    which route mpv, FFmpeg or GStreamer would take now, and why
  slot-plan                     the supervised qualification jobs for a later slot (opens nothing)
  slot-run --slot TOKEN         run them (slot only; never run by the offline tests)
  qualify RUNDIR --slot TOKEN   classify a slot run against refs/; write records only for hardware passes
  trial plan|verify-boot|initramfs
                                the one-start firmware trial: loader proof, the read-only on-trial check,
                                and whether the bundle's initramfs could probe AVD before the real root

Commands that start a decoder (refs build|verify, players run, slot-run) only print their capped plan
unless --run is given; every program runs through lab/limits.py (memory, CPU, wall time, new tasks,
written-file size, captured output) with explicit frame caps.

Exit codes: 0 pass or hardware route, 1 failure or safety refusal, 2 unavailable or software fallback.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import re
import shutil
import sys
import tempfile

sys.dont_write_bytecode = True   # never leave __pycache__ here or in the reused media guards
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from lab import frames, limits, pins as pinmod, players, routes, trial, vectors  # noqa: E402

FIX = HERE / 'fixtures'
VECTORS = HERE / 'vectors'
REFS = HERE / 'refs' / 'refs.json'
EVIDENCE = HERE / 'evidence'
DL = HERE / 'scratch' / 'dl-libva'
PKG = DL / 'libva-v4l2-request-avd-1.3.r11-13-aarch64.pkg.tar.xz'
FF = ['/usr/bin/ffmpeg', '-hide_banner', '-nostdin', '-v', 'error', '-xerror', '-threads', '1']
# Independent software decoders used to cross-check a reference where FFmpeg has a second one.
# This FFmpeg has no libaom decoder (and its native av1 decoder is hwaccel-only), so AV1 is cross-checked
# with libaom's own aomdec, writing raw frames (8-bit, or 16-bit little-endian for 10-bit).
CROSS = {'av1': 'aomdec', 'vp9': 'libvpx-vp9', 'vp8': 'libvpx'}
PRIMARY = {'av1': 'libdav1d', 'vp9': 'vp9', 'h264': 'h264', 'hevc': 'hevc', 'vp8': 'vp8', 'mpeg2': 'mpeg2video'}
WEBAPPS = pinmod.SUMMIT / 'webapps' / 'fixtures'
# name: (codec, bit depth, source, GStreamer can parse it with the minimal plugin set)
TABLE = {
    'clip-av1.ivf': ('av1', 8, 'webapps', True),
    'clip-av1.webm': ('av1', 8, 'webapps', False),
    'clip-vp9.ivf': ('vp9', 8, 'webapps', True),
    'clip-h264.264': ('h264', 8, 'webapps', True),
    'clip-h264.mp4': ('h264', 8, 'webapps', False),
    'clip-hevc.hevc': ('hevc', 8, 'make_extra.sh', True),
    'clip-h264hi10.264': ('h264', 10, 'make_extra.sh', True),
    'clip-vp9p2.ivf': ('vp9', 10, 'make_extra.sh', True),
    'clip-av1-10.ivf': ('av1', 10, 'make_extra.sh', True),
    'clip-vp8.ivf': ('vp8', 8, 'make_extra.sh', False),
    'clip-mpeg2.m2v': ('mpeg2', 8, 'make_extra.sh', False),
}


def emit(obj, code):
    json.dump(obj, sys.stdout, indent=1)
    sys.stdout.write('\n')
    return code


KEYRING = HERE / 'keys' / 'aurora-alarm.gpg'
RELEASE_URL = ('https://github.com/aurora-silicon/alarm-aurora/releases/download/testing-20261221.8/'
               'libva-v4l2-request-avd-1.3.r11-13-aarch64.pkg.tar.xz')


def keyring():
    return HERE / pinmod.load()['keyring']['path']


def draft_pins(pkg, sig, keyring_path, expect_sha, fingerprint, runner=pinmod.capped_run):
    """Pins from two independent facts: the release API's digest of the package, and a VALIDSIG by the
    Aurora packaging key. The driver digest is then read from the verified package."""
    digest = pinmod.sha256_file(pkg)
    pinmod.need(digest == expect_sha, f'package digest {digest} is not the published {expect_sha}')
    fpr = pinmod.gpgv(pkg, sig, keyring_path, runner)
    pinmod.need(fpr == fingerprint, f'signature: VALIDSIG {fpr}, wanted {fingerprint}')
    files, meta = pinmod.summary(pkg)
    info = pinmod.text_member(pkg, '.PKGINFO')
    field = {k.strip(): v.strip() for k, _, v in (ln.partition('=') for ln in info.splitlines()) if _}
    return {'schema': 'bridge79-avdlab-pins/1',
            'package': {'name': field.get('pkgname'), 'version': field.get('pkgver'), 'url': RELEASE_URL,
                        'sha256': digest, 'size': os.path.getsize(pkg), 'builddate': field.get('builddate'),
                        'signature_sha256': pinmod.sha256_file(sig)},
            'keyring': {'path': os.path.relpath(keyring_path, HERE), 'sha256': pinmod.sha256_file(keyring_path),
                        'fingerprint': fingerprint},
            'driver': {'member': pinmod.DRIVER_MEMBER, 'sha256': files[pinmod.DRIVER_MEMBER]['sha256'],
                       'size': files[pinmod.DRIVER_MEMBER]['size']},
            'source': {'commit': '50a08c741eb22a7cc155b65d0c06b017fa70e506',
                       'tarball_sha256': 'e401c3716c5068dfc616ec54580fd1186829e38ab27d851db22df093070d9378'},
            'not_staged': sorted(n for n, r in files.items() if n != pinmod.DRIVER_MEMBER and r['type'] != 'dir')}


# ---------------------------------------------------------------- pins
def cmd_pins(a):
    pkg, sig = Path(a.pkg or PKG), Path(str(a.pkg or PKG) + '.sig')
    if a.action == 'draft':
        pins = draft_pins(pkg, sig, KEYRING, a.expect_sha, a.fingerprint)
        if not pinmod.PINS.exists():
            pinmod.PINS.write_text(json.dumps(pins, indent=1) + '\n')
        return emit({'pins': pins, 'written': pinmod.load() == pins}, 0)
    pins = pinmod.load()
    if a.action == 'verify':
        rows = pinmod.verify_package(pins, pkg, sig, keyring())
        ok, why = pinmod.check_staged(pins)
        return emit({'package': rows, 'staged': {'ok': ok, 'detail': why.replace(str(Path.home()), '~')}},
                    0 if all(r['ok'] for r in rows) else 1)
    if a.action == 'inspect':
        files, meta = pinmod.summary(pkg)
        facts = pinmod.driver_facts(pinmod.read_member(pkg, pinmod.DRIVER_MEMBER), pinmod.installed_va_minor() or 0)
        out = {'files': files, 'driver': facts, 'installed_va_minor': pinmod.installed_va_minor(),
               'not_staged': sorted(n for n in files if n != pinmod.DRIVER_MEMBER and files[n]['type'] != 'dir')}
        return emit(out, 0 if facts['libva_compatible'] else 1)
    target = pinmod.stage(pins, pkg, sig, keyring())
    return emit({'staged': str(target).replace(str(Path.home()), '~')}, 0)


# ---------------------------------------------------------------- fixtures
def sums(path):
    out = {}
    for line in limits.read_text_capped(path, 64 << 10).splitlines():
        if line.strip():
            digest, name = line.split()
            out[name] = digest
    return out


def cmd_fixtures(a):
    rows, ok = {}, True
    if a.action == 'check':
        for name, spec in fixtures().items():
            digest = pinmod.sha256_file(FIX / name) if (FIX / name).exists() else None
            rows[name] = digest == spec['sha256']
        web = sums(WEBAPPS / 'SHA256SUMS') if (WEBAPPS / 'SHA256SUMS').exists() else {}
        for name, spec in fixtures().items():
            if spec['source'] == 'webapps' and name in web:
                rows[name] = rows[name] and web[name] == spec['sha256']
        return emit({'ok': all(rows.values()), 'clips': rows}, 0 if all(rows.values()) else 1)
    web = sums(WEBAPPS / 'SHA256SUMS')
    index = {}
    for name, (codec, depth, source, gst) in TABLE.items():
        dst = FIX / name
        if source == 'webapps':
            src = WEBAPPS / name
            if pinmod.sha256_file(src) != web.get(name):
                return emit({'ok': False, 'error': f'{name}: webapps copy differs from its SHA256SUMS'}, 1)
            if not dst.exists():
                shutil.copyfile(src, dst)
        if not dst.exists():
            ok = False
            rows[name] = 'missing: run fixtures/make_extra.sh fixtures'
            continue
        possible = routes.eligible(codec, depth, width=frames.W, height=frames.H)[0]
        index[name] = {'codec': codec, 'bit_depth': depth, 'width': frames.W, 'height': frames.H,
                       'frames': frames.N, 'sha256': pinmod.sha256_file(dst), 'source': source,
                       'avd': possible, 'gst': gst and possible}
        rows[name] = 'ok'
    if ok:
        (FIX / 'FIXTURES.json').write_text(json.dumps(index, indent=1) + '\n')
        (FIX / 'SHA256SUMS').write_text(''.join(f"{v['sha256']}  {n}\n" for n, v in index.items()))
    return emit({'ok': ok, 'clips': rows}, 0 if ok else 1)


# ---------------------------------------------------------------- refs
def fixtures():
    return json.loads(limits.read_text_capped(FIX / 'FIXTURES.json'))


class RunRefused(RuntimeError):
    """A decoding command was called without --run."""


def need_run(a):
    if not getattr(a, 'run', False):
        raise RunRefused('this command starts decoders; it prints its capped plan unless --run is given')


def frame_cap(spec):
    """Frames a job may produce: the expected count plus one, so an extra frame is seen, never unbounded."""
    return int(spec['frames']) + 1


def sandboxed(argv, work, cap, profile='decode', stdout_path=None):
    """A device-free job in bubblewrap under lab/limits.py with the fixtures and vectors read-only.

    cap: the byte cap for stdout or for the file the job writes."""
    lim = limits.PROFILES[profile].scaled(stdout_bytes=cap, file_bytes=max(cap, 1 << 20))
    cmd = routes.bwrap(argv, [], work, ro=[(FIX, '/fix'), (VECTORS, '/vec')])
    return limits.run(cmd, lim, stdout_path=stdout_path, env={'PATH': '/usr/bin', 'LC_ALL': 'C.UTF-8'})


def md5_text_cap(n_frames):
    return 4096 + 96 * n_frames          # framemd5 lines are about 70 bytes


def decode_md5(name, spec, work, decoder):
    fmt = 'yuv420p10le' if spec['bit_depth'] > 8 else 'yuv420p'
    argv = [*FF, '-c:v', decoder, '-i', f'/fix/{name}', '-map', '0:v:0', '-frames:v', str(frame_cap(spec)),
            '-pix_fmt', fmt, '-f', 'framemd5', '-']
    r = sandboxed(argv, work, md5_text_cap(frame_cap(spec)))
    if not r.ok:
        return None, f'{r.stopped or r.rc}: {r.stderr[-300:]}'
    return frames.framemd5(r.stdout.decode()), None


def decode_aomdec(name, spec, work):
    out = Path(work) / 'aomdec.yuv'
    size = frames.frame_bytes(spec['width'], spec['height'], spec['bit_depth'])
    r = sandboxed(['/usr/bin/aomdec', '--rawvideo', f'--limit={frame_cap(spec)}', '-o', '/work/aomdec.yuv',
                   f'/fix/{name}'], work, size * frame_cap(spec))
    try:
        if not r.ok:
            return None, f'{r.stopped or r.rc}: {r.stderr[-300:]}'
        return [frames.md5(f) for f in limits.iter_frames(out, size, frame_cap(spec))], None
    except (OSError, limits.CapError) as exc:
        return None, str(exc)
    finally:
        out.unlink(missing_ok=True)


def decode_rgb(name, spec, work, decoder):
    # Every fixture is BT.709 limited range by construction; VP8 and raw MPEG-2 may not say so, and FFmpeg
    # would then convert with BT.601. Fix the input matrix so the pattern check measures the decode only.
    argv = [*FF, '-c:v', decoder, '-i', f'/fix/{name}', '-map', '0:v:0', '-frames:v', str(frame_cap(spec)), '-vf',
            'scale=in_color_matrix=bt709:in_range=tv,format=rgb24', '-f', 'rawvideo', '-']
    size = spec['width'] * spec['height'] * 3
    r = sandboxed(argv, work, size * frame_cap(spec))
    if not r.ok:
        return []
    return [r.stdout[i:i + size] for i in range(0, len(r.stdout), size)]


def build_refs():
    out = {'schema': 'bridge79-avdlab-refs/1', 'canonical': 'tight yuv420p (8-bit) or yuv420p10le (10-bit), '
           'presentation order, md5 per frame as printed by ffmpeg -f framemd5', 'clips': {}}
    ok = True
    with tempfile.TemporaryDirectory(prefix='b79avd-') as tmp:
        for name, spec in fixtures().items():
            digest = pinmod.sha256_file(FIX / name)
            primary = PRIMARY[spec['codec']]
            md5, err = decode_md5(name, spec, tmp, primary)
            cross = CROSS.get(spec['codec'])
            cmd5, cerr = (decode_aomdec(name, spec, tmp) if cross == 'aomdec' else
                          decode_md5(name, spec, tmp, cross) if cross else (None, None))
            pat = frames.pattern_ok(decode_rgb(name, spec, tmp, primary))
            row = {'sha256': digest, 'codec': spec['codec'], 'bit_depth': spec['bit_depth'],
                   'frames': len(md5 or []), 'primary_decoder': primary, 'framemd5': md5,
                   'cross_decoder': cross, 'cross_agrees': None if not cross else (cmd5 == md5),
                   'pattern': pat, 'error': err or cerr}
            row['ok'] = (digest == spec['sha256'] and md5 is not None and len(md5) == spec['frames'] and pat['ok']
                         and row['cross_agrees'] is not False)
            ok &= row['ok']
            out['clips'][name] = row
    return out, ok


def refs_plan():
    """The capped jobs refs build/verify would start, without starting them."""
    jobs = []
    for name, spec in fixtures().items():
        cap = frame_cap(spec)
        jobs.append({'clip': name, 'decoders': [PRIMARY[spec['codec']]] + ([CROSS[spec['codec']]]
                                                                          if spec['codec'] in CROSS else []),
                     'frame_cap': cap, 'stdout_cap': md5_text_cap(cap),
                     'rgb_cap': spec['width'] * spec['height'] * 3 * cap})
    return {'limits': limits.PROFILES['decode'].__dict__, 'jobs': jobs}


def cmd_refs(a):
    try:
        need_run(a)
    except RunRefused as exc:
        return emit({'ran': False, 'reason': str(exc), 'plan': refs_plan()}, 2)
    built, ok = build_refs()
    if a.action == 'build':
        REFS.parent.mkdir(exist_ok=True)
        tmp = REFS.with_suffix('.tmp')
        tmp.write_text(json.dumps(built, indent=1) + '\n')
        tmp.replace(REFS)
        return emit({'ok': ok, 'clips': {k: {x: v[x] for x in ('frames', 'cross_agrees', 'ok')}
                                         for k, v in built['clips'].items()}}, 0 if ok else 1)
    saved = json.loads(limits.read_text_capped(REFS, 4 << 20))
    diff = {k: frames.compare(v['framemd5'] or [], saved['clips'].get(k, {}).get('framemd5') or [])
            for k, v in built['clips'].items()}
    same = ok and all(d['equal'] for d in diff.values()) and set(diff) == set(saved['clips'])
    return emit({'ok': same, 'clips': diff}, 0 if same else 1)


# ---------------------------------------------------------------- vectors and player checks
VECTORS_JSON = VECTORS / 'VECTORS.json'
SEEKS = (('clip-h264.mp4', 45, 5), ('clip-av1.webm', 45, 5), ('clip-h264-bframes.mp4', 45, 5),
         ('clip-hevc-bframes.mp4', 45, 5))


# Staged fixtures (fixtures/make_extra.sh, section 'staged'; generated only in a granted slot, then
# added to TABLE and refs): B-frame reordering for seeks, odd crops, HDR colour tags.
PENDING_FIXTURES = {
    'clip-h264-bframes.mp4': {'codec': 'h264', 'bit_depth': 8, 'purpose': 'B-frame reorder, edit list, seeks'},
    'clip-hevc-bframes.mp4': {'codec': 'hevc', 'bit_depth': 8, 'purpose': 'B-pyramid reorder, seeks'},
    'clip-crop-h264.264': {'codec': 'h264', 'bit_depth': 8, 'tags': {'width': 250, 'height': 142},
                           'purpose': 'frame cropping 256x144 coded, 250x142 shown'},
    'clip-crop-hevc.hevc': {'codec': 'hevc', 'bit_depth': 8, 'tags': {'width': 250, 'height': 142},
                            'purpose': 'conformance window crop'},
    'clip-hdr-vp9p2.webm': {'codec': 'vp9', 'bit_depth': 10,
                            'tags': {'pix_fmt': 'yuv420p10le', 'color_primaries': 'bt2020',
                                     'color_transfer': 'smpte2084', 'color_space': 'bt2020nc', 'color_range': 'tv'},
                            'purpose': 'BT.2020/PQ container tags (no mastering metadata: no muxer tool)'},
    'clip-hdr-av1.ivf': {'codec': 'av1', 'bit_depth': 10,
                         'tags': {'pix_fmt': 'yuv420p10le', 'color_primaries': 'bt2020',
                                  'color_transfer': 'smpte2084', 'color_space': 'bt2020nc', 'color_range': 'tv'},
                         'purpose': 'BT.2020/PQ in the AV1 sequence header'},
}


def cmd_vectors(a):
    built = json.loads(json.dumps(vectors.manifest(VECTORS)))       # as stored: tuples become lists
    if a.action == 'write':
        VECTORS_JSON.write_text(json.dumps(built, indent=1) + '\n')
    else:
        saved = json.loads(limits.read_text_capped(VECTORS_JSON, 1 << 20))
        if saved != built:
            return emit({'ok': False, 'reason': 'VECTORS.json differs from the files'}, 1)
    rows = {n: {'bytes': v['bytes'], 'frames': v['frames'], 'size': f"{v['width']}x{v['height']}",
                'source_md5_ok': v.get('source_md5_ok'), 'upstream_sha1_ok': v.get('upstream_sha1_ok'),
                'structure': v['structure']}
            for n, v in built['vectors'].items()}
    ok = all(v.get('source_md5_ok', True) and v.get('upstream_sha1_ok', True) for v in built['vectors'].values())
    return emit({'ok': ok, 'vectors': rows}, 0 if ok else 1)


def player_clips():
    """Every fixture and vector with its reference, as players.plan() takes them."""
    refs = json.loads(limits.read_text_capped(REFS, 4 << 20))['clips']
    clips = {}
    for name, spec in fixtures().items():
        ref = refs.get(name) or {}
        clips[name] = {**spec, 'path': f'/fix/{name}', 'framemd5': ref.get('framemd5'),
                       'gst_parse': name.endswith(('.ivf', '.264', '.hevc'))}
    for name, v in json.loads(limits.read_text_capped(VECTORS_JSON, 1 << 20))['vectors'].items():
        clips[name] = {'codec': v['codec'], 'bit_depth': v['bit_depth'], 'width': v['width'], 'height': v['height'],
                       'frames': v['frames'], 'framemd5': v['framemd5'], 'whole_md5': v['whole_md5'],
                       'output_format': v['output_format'], 'path': f'/vec/{name}',
                       'gst_parse': name.endswith(('.ivf', '.bit'))}
    return clips


def cmd_players(a):
    clips = player_clips()
    seeks = [(n, s, c) for n, s, c in SEEKS if n in clips and clips[n].get('framemd5')]
    checks = players.plan(clips, seek_clips=seeks)
    summary = {'checks': len(checks), 'by_player': {},
               'pending_fixtures': {n: p['purpose'] for n, p in PENDING_FIXTURES.items() if n not in clips},
               'limits': {k: v.__dict__ for k, v in limits.PROFILES.items()}}
    for c in checks:
        summary['by_player'].setdefault(c['player'], {}).setdefault(c['expect'], 0)
        summary['by_player'][c['player']][c['expect']] += 1
    if a.action == 'plan' or not a.run:
        out = {'ran': False, **summary}
        if a.action == 'run':
            out['reason'] = 'player checks start decoders; add --run inside a granted slot'
        if a.verbose:
            out['plan'] = checks
        return emit(out, 0 if a.action == 'plan' else 2)
    rows = []  # pragma: no cover - runs only with --run in a slot
    with tempfile.TemporaryDirectory(prefix='b79avd-players-') as tmp:
        for c in checks:
            work = Path(tmp) / c['id']
            work.mkdir(mode=0o700)
            ro = [(FIX, '/fix'), (VECTORS, '/vec')]
            lim = players.run_limits(c)
            r = limits.run(routes.bwrap(c['argv'], [], work, c['env'], ro=ro), lim,
                           env={'PATH': '/usr/bin', 'LC_ALL': 'C.UTF-8'})
            second = None
            if c['then'] and r.ok:
                second = limits.run(routes.bwrap(c['then'], [], work, players.SANDBOX_ENV, ro=ro),
                                    limits.PROFILES['decode'].scaled(stdout_bytes=players.md5_cap(c['frame_cap'] + 1)),
                                    env={'PATH': '/usr/bin', 'LC_ALL': 'C.UTF-8'})
            try:
                log = work / 'mpv.log'
                text = limits.read_text_capped(log, 256 << 10) if log.exists() else ''
                rows.append(players.evaluate(c, r, second, text))
            except limits.CapError as exc:
                rows.append({'id': c['id'], 'expect': c['expect'], 'ok': False, 'observed': str(exc)})
            shutil.rmtree(work)
    verdict = players.suite_verdict(rows)
    path = EVIDENCE / f"players-{dt.datetime.now(dt.UTC).strftime('%Y%m%dT%H%M%SZ')}.json"
    path.write_text(json.dumps({'verdict': verdict, 'rows': rows}, indent=1))
    return emit({'ran': True, 'verdict': verdict, 'evidence': path.name}, 0 if verdict['ok'] else 1)


# ---------------------------------------------------------------- routes
def cmd_route(a):
    out = routes.plan(a.client, a.file, a.codec, bit_depth=a.bit_depth, chroma=a.chroma, interlaced=a.interlaced,
                      width=a.width, height=a.height, display=not a.headless)
    out['env'] = {k: v.replace(str(Path.home()), '~') for k, v in out['env'].items()}
    return emit(out, 0 if out['route'] != 'software' else 2)


# ---------------------------------------------------------------- slot
MPV_SLOT = ['--no-config', '--no-load-scripts', '--no-ytdl', '--untimed', '--msg-level=all=warn,vd=v',
            '--msg-module']
MPV_HW = re.compile(r'Using hardware decoding \(vaapi(?:-copy)?\)')


def mpv_used_hardware(meta, log):
    """mpv evidence: exit 0, its own 'Using hardware decoding (vaapi-copy)' line, and AVD interrupts."""
    before, after = meta.get('irq_before'), meta.get('irq_after')
    delta = after - before if isinstance(before, int) and isinstance(after, int) else None
    said = bool(MPV_HW.search(log or '') or MPV_HW.search(meta.get('stderr') or ''))
    return {'used_hardware': meta.get('rc') == 0 and said and bool(delta and delta > 0), 'rc': meta.get('rc'),
            'irq_delta': delta, 'mpv_reported_hwdec': said}


def slot_jobs(nodes, pins):
    """Every fixture through both hardware routes, each in its own sandbox, plus interrupt sampling."""
    env = routes.driver_env(pinmod.staged_dir(pins), nodes['media'] or '/dev/media-missing')
    jobs = []
    for name, spec in fixtures().items():
        if not spec['avd']:
            continue                     # software-only codec: nothing to qualify on AVD
        path = f'/fix/{name}'
        cap = frame_cap(spec)
        raw = frames.frame_bytes(spec['width'], spec['height'], spec['bit_depth']) * cap
        jobs.append({'name': f'vaapi-{name}', 'route': 'vaapi', 'clip': name, 'stdout': f'vaapi-{name}.framemd5',
                     'argv': routes.ffmpeg_decode_args(path, 'vaapi', spec['bit_depth'], max_frames=cap), 'env': env,
                     'devices': [nodes['video'], nodes['media'], routes.RENDER], 'sysfs': False,
                     'file_cap': md5_text_cap(cap), 'frame_cap': cap})
        mpv = routes.mpv_args(path, 'vaapi', display=False, frames=cap)
        mpv[1:1] = MPV_SLOT
        jobs.append({'name': f'mpv-{name}', 'route': 'mpv', 'clip': name, 'stdout': f'mpv-{name}.log',
                     'argv': mpv, 'env': env, 'devices': [nodes['video'], nodes['media'], routes.RENDER],
                     'sysfs': False, 'file_cap': 256 << 10, 'frame_cap': cap})
        if spec['gst']:
            jobs.append({'name': f'v4l2codecs-{name}', 'route': 'v4l2codecs', 'clip': name, 'stdout': None,
                         'argv': routes.gst_decode_args(path, spec['codec'], f'/work/v4l2codecs-{name}.yuv',
                                                        spec['bit_depth'], max_frames=cap),
                         'env': {'GST_REGISTRY': '/work/gst-registry.bin', 'GST_REGISTRY_FORK': 'no',
                                 'GST_PLUGIN_SYSTEM_PATH_1_0': '/work/gst-plugins', 'GST_PLUGIN_PATH_1_0': ''},
                         'devices': [nodes['video'], nodes['media']], 'sysfs': True,
                         'file_cap': raw, 'frame_cap': cap})
    return jobs


def cmd_slot_plan(a):
    pins = pinmod.load()
    nodes = routes.avd_nodes()
    gates = {r: routes.gate(r, 'h264', pins=pins)[1] for r in ('vaapi', 'v4l2codecs')}
    jobs = slot_jobs(nodes, pins)
    for j in jobs:
        j['env'] = {k: v.replace(str(Path.home()), '~') for k, v in j['env'].items()}
        j['limits'] = limits.PROFILES['hardware'].scaled(file_bytes=j['file_cap']).__dict__
    ready = bool(nodes['video'] and nodes['media'] and nodes['bound'])
    return emit({'ready': ready, 'nodes': nodes, 'gates_without_records': gates, 'jobs': jobs,
                 'gst_plugins': ['coreelements', 'videoparsersbad', 'ivfparse', 'v4l2codecs', 'videoconvertscale'],
                 'evidence_per_job': ['exit code', 'framemd5 or tight raw output', '/proc/interrupts .avd delta'],
                 'opens_devices': False}, 0 if ready else 2)


def cmd_slot_run(a):  # pragma: no cover - supervised slot only
    if not a.run:
        return emit({'ran': False, 'reason': 'slot-run starts hardware decoders; add --run inside the slot'}, 2)
    sys.path.insert(0, str(routes.MEDIA))
    from live import guard, metrics  # bridge79/media guards, read-only reuse
    guard.need(guard.SLOT.fullmatch(a.slot or ''), 'a slot token is required')
    pins = pinmod.load()
    nodes = routes.avd_nodes()
    guard.need(nodes['bound'] and nodes['video'] and nodes['media'], 'AVD is not bound')
    guard.need(routes.speakers_locked(), 'speaker protection parameter is not at its safe value')
    guard.need(routes.firmware_digest() == routes.FIRMWARE_SHA256, 'firmware is not the pinned image')
    ok, why = pinmod.check_staged(pins)
    guard.need(ok, why)
    out = Path(a.out)
    out.mkdir(mode=0o700, parents=True, exist_ok=False)
    release = os.uname().release
    (out / 'run.json').write_text(json.dumps({
        'slot': a.slot, 'release': release, 'driver_sha256': pins['driver']['sha256'],
        'firmware_sha256': routes.firmware_digest(), 'module_sha256': routes.module_digest(release),
        'refs_sha256': pinmod.sha256_file(REFS), 'nodes': nodes}))
    thermal = guard.Thermal()
    with guard.lease(), guard.workdir() as work:
        guard.need(thermal.sample() < guard.START_MAX_C, 'start temperature too high')
        plugins = work / 'gst-plugins'
        plugins.mkdir()
        for p in ('coreelements', 'videoparsersbad', 'ivfparse', 'v4l2codecs', 'videoconvertscale'):
            (plugins / f'libgst{p}.so').symlink_to(f'/usr/lib/gstreamer-1.0/libgst{p}.so')
        for job in slot_jobs(nodes, pins):
            for d in job['devices']:
                if d != routes.RENDER:   # the compositor always holds the render node; AVD nodes must be idle
                    guard.need(guard.idle(d), f'{d} busy')
            argv = routes.bwrap(job['argv'], job['devices'], work, job['env'], sysfs=job['sysfs'],
                                ro=[(FIX, '/fix')])
            before = metrics.interrupts(limits.read_text_capped('/proc/interrupts', 4 << 20), 'avd')
            lim = limits.PROFILES['hardware'].scaled(file_bytes=job['file_cap'])
            r = limits.run(argv, lim, cwd=work, tick=thermal.sample, env={'PATH': '/usr/bin', 'LC_ALL': 'C.UTF-8'},
                           stdout_path=work / job['stdout'] if job['stdout'] else None)
            rc = None if r.stopped else r.rc
            tail, secs = (f'stopped by {r.stopped}; ' if r.stopped else '') + r.stderr, r.seconds
            after = metrics.interrupts(limits.read_text_capped('/proc/interrupts', 4 << 20), 'avd')
            produced = work / (job['stdout'] or f"{job['name']}.yuv")
            if produced.exists():
                shutil.copyfile(produced, out / produced.name)
            (out / f"{job['name']}.json").write_text(json.dumps(
                {'rc': rc, 'seconds': secs, 'stderr': tail[-600:], 'irq_before': before, 'irq_after': after}))
    return emit({'run': str(out), 'thermal_peak_c': thermal.peak}, 0)


def qualify_clip(meta, got, ref, expect_reject=False):
    """Outcome and evidence of one slot job. meta: the job's json; got: decoded md5 list or None.

    Hardware proof is the AVD interrupt counter advancing during the job. A non-zero exit is an
    expected_rejection only for a fixture marked as one AVD must refuse; otherwise it stays a failure
    (reported as untested with its exit code), so a crash can never count as a clean refusal."""
    before, after = meta.get('irq_before'), meta.get('irq_after')
    delta = after - before if isinstance(before, int) and isinstance(after, int) else None
    rc = meta.get('rc')
    result = frames.compare(got, ref['framemd5']) if got is not None and ref.get('framemd5') else None
    outcome = frames.classify(result, ran=rc == 0, hardware=bool(delta and delta > 0),
                              rejected=expect_reject and rc not in (0, None))
    return {'outcome': outcome, 'rc': rc, 'irq_delta': delta,
            'first_mismatch': result and result['first_mismatch'], 'frames': result and result['frames']}


def qualify_run(rundir, refs, fixture_specs=None):
    """{route: {codec: {clip: evidence}}} from a slot run directory. Reads files only."""
    specs = fixture_specs or {}
    res = {}
    for name, ref in refs['clips'].items():
        for route in ('vaapi', 'v4l2codecs'):
            meta_path = Path(rundir) / f'{route}-{name}.json'
            if not meta_path.exists():
                continue
            meta = json.loads(limits.read_text_capped(meta_path, 64 << 10))
            spec = specs.get(name, {})
            cap = int(spec.get('frames', len(ref.get('framemd5') or []))) + 1
            if route == 'vaapi':
                p = Path(rundir) / f'vaapi-{name}.framemd5'
                try:
                    got = frames.framemd5(limits.read_text_capped(p, md5_text_cap(cap))) if p.exists() else None
                except limits.CapError:
                    got = None
            else:
                p = Path(rundir) / f'v4l2codecs-{name}.yuv'
                try:
                    size = frames.frame_bytes(spec.get('width', frames.W), spec.get('height', frames.H),
                                              ref['bit_depth'])
                    got = [frames.md5(f) for f in limits.iter_frames(p, size, cap)]
                except (OSError, limits.CapError):
                    got = None
            row = qualify_clip(meta, got, ref, specs.get(name, {}).get('expect_reject', False))
            res.setdefault(route, {}).setdefault(ref['codec'], {})[name] = row
        meta_path = Path(rundir) / f'mpv-{name}.json'
        if meta_path.exists():
            log = Path(rundir) / f'mpv-{name}.log'
            row = mpv_used_hardware(json.loads(limits.read_text_capped(meta_path, 64 << 10)),
                                    limits.read_text_capped(log, 256 << 10) if log.exists() else '')
            res.setdefault('mpv', {}).setdefault(ref['codec'], {})[name] = row
    return res


def cmd_qualify(a):
    refs = json.loads(limits.read_text_capped(REFS, 4 << 20))
    res = qualify_run(a.rundir, refs, fixtures())
    build, release = routes.platform()
    written, refused = {}, None
    try:
        run = json.loads(limits.read_text_capped(Path(a.rundir) / 'run.json', 64 << 10))
    except (OSError, ValueError, limits.CapError):
        run = {}
    if a.slot:
        pins = pinmod.load()
        now = {'slot': a.slot, 'release': release, 'driver_sha256': pins['driver']['sha256'],
               'firmware_sha256': routes.FIRMWARE_SHA256, 'module_sha256': routes.module_digest(release),
               'refs_sha256': pinmod.sha256_file(REFS)}
        refused = next((f'run {k} differs from this system' for k, v in now.items() if run.get(k) != v), None)
        if build is None:
            refused = 'not a J716c on build 58 or 79'
    if a.slot and not refused:
        for route, codecs in res.items():
            if route == 'mpv':
                continue                 # evidence for the vaapi record, not a route of its own
            for codec, clips in codecs.items():
                expected = {n for n, f in fixtures().items()
                            if f['codec'] == codec and f['avd'] and (route == 'vaapi' or f['gst'])}
                if set(clips) != expected or any(v['outcome'] != 'hardware_pass' for v in clips.values()):
                    continue
                if route == 'vaapi':     # mpv must also have decoded every clip of the codec on AVD
                    seen = res.get('mpv', {}).get(codec, {})
                    if set(seen) != expected or not all(v['used_hardware'] for v in seen.values()):
                        continue
                rec = {'schema': routes.SCHEMA, 'route': route, 'codec': codec, 'release': release, 'board': 'j716c',
                       'clips': {n: v['outcome'] for n, v in clips.items()}, 'slot': a.slot,
                       'depths': sorted({fixtures()[n]['bit_depth'] for n in clips}),
                       'firmware_sha256': routes.FIRMWARE_SHA256,
                       'module_sha256': routes.module_digest(release),
                       'created': dt.datetime.now(dt.UTC).strftime('%Y-%m-%dT%H:%M:%SZ')}
                if route == 'vaapi':
                    rec['driver_sha256'] = pins['driver']['sha256']
                path = routes.record_path(route, codec, release)
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
                fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600)
                with os.fdopen(fd, 'w') as f:
                    json.dump(rec, f, indent=1)
                written[f'{route}/{codec}'] = str(path).replace(str(Path.home()), '~')
    passed = all(v.get('outcome') == 'hardware_pass' or v.get('used_hardware')
                 for c in res.values() for clips in c.values() for v in clips.values())
    return emit({'outcomes': res, 'records': written, 'records_refused': refused}, 0 if res and passed else 1)


# ---------------------------------------------------------------- trial
def cmd_trial(a):
    if a.action == 'plan':
        out = trial.render(Path(a.loader) if a.loader else trial.KTRIAL / 'bundles/eye79/loaders/guarded.bin',
                           a.slot)
        return emit(out, 0 if all(c['ok'] for c in out['checks']) else 1)
    if a.action == 'initramfs':
        out = trial.initramfs_avd(a.loader or trial.KTRIAL / 'bundles/eye79/efi/aurora/eye79/initramfs.cpio.gz')
        return emit(out, 0 if out['probe_needs_real_root'] else 1)
    out = trial.verify_boot()
    return emit(out, {'bound': 0, 'setup-mismatch': 1}.get(out['state'], 2))


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest='cmd', required=True)
    s = sub.add_parser('pins')
    s.add_argument('action', choices=('draft', 'verify', 'inspect', 'stage'))
    s.add_argument('--pkg', help='package file (signature next to it)')
    s.add_argument('--expect-sha', help='draft: the digest the release API publishes for the package')
    s.add_argument('--fingerprint', default='A33623FB30665BEFAA0FFB6DE35EC749219B20F7',
                   help='draft: the Aurora packaging key')
    s = sub.add_parser('fixtures')
    s.add_argument('action', choices=('write', 'check'))
    s = sub.add_parser('refs')
    s.add_argument('action', choices=('build', 'verify'))
    s.add_argument('--run', action='store_true', help='start the capped decoders (otherwise print the plan)')
    s = sub.add_parser('vectors')
    s.add_argument('action', choices=('write', 'check'))
    s = sub.add_parser('players')
    s.add_argument('action', choices=('plan', 'run'))
    s.add_argument('--run', action='store_true', help='start the capped decoders (only in a granted slot)')
    s.add_argument('--verbose', action='store_true', help='print every planned command')
    s = sub.add_parser('route')
    s.add_argument('action', choices=('plan',))
    s.add_argument('--client', choices=('mpv', 'ffmpeg', 'gstreamer'), required=True)
    s.add_argument('--codec', required=True)
    s.add_argument('--bit-depth', type=int, default=8)
    s.add_argument('--chroma', default='420')
    s.add_argument('--interlaced', action='store_true')
    s.add_argument('--width', type=int)
    s.add_argument('--height', type=int)
    s.add_argument('--headless', action='store_true')
    s.add_argument('file')
    sub.add_parser('slot-plan')
    s = sub.add_parser('slot-run')
    s.add_argument('--slot', required=True)
    s.add_argument('--run', action='store_true', help='required: this starts hardware decoders')
    s.add_argument('--out', required=True)
    s = sub.add_parser('qualify')
    s.add_argument('rundir')
    s.add_argument('--slot')
    s = sub.add_parser('trial')
    s.add_argument('action', choices=('plan', 'verify-boot', 'initramfs'))
    s.add_argument('--loader', help='plan: guarded loader; initramfs: the image')
    s.add_argument('--slot', default='aurora/eye79')
    a = p.parse_args(argv)
    return {'pins': cmd_pins, 'fixtures': cmd_fixtures, 'refs': cmd_refs, 'vectors': cmd_vectors,
            'players': cmd_players, 'route': cmd_route, 'slot-plan': cmd_slot_plan,
            'slot-run': cmd_slot_run, 'qualify': cmd_qualify, 'trial': cmd_trial}[a.cmd](a)


if __name__ == '__main__':
    limits.cap_self()
    sys.exit(main())
