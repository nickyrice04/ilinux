#!/usr/bin/env python3
"""The program beside the installed Hyprland, in a private headless session with a make-believe /sys: does the real compositor say what tests/room.c says?
Uses ../load/lab/stack.sh. Takes two minutes. Nothing reaches the owner's session, screen or keys."""
import os, shutil, signal, subprocess as sp, sys, time
from pathlib import Path
L = Path(__file__).resolve().parent.parent; TOP = L / f'tests/tmp-{os.getpid()}'; R = Path(f'/run/user/{os.getuid()}/light-nest-{os.getpid()}'); bad = 0
def ok(good, text):
    global bad; bad += not good; print(('ok    ' if good else 'FAIL  ') + text, flush=True)
def real(): return [Path(p).read_text().strip() for p in ('/sys/class/backlight/apple-panel-bl/brightness',)]
def wait(f, secs):
    t = time.monotonic()
    while time.monotonic() - t < secs:
        if f(): return time.monotonic() - t
        time.sleep(.02)
S = TOP / 'root/sys'; B = S / 'class/backlight/apple-panel-bl/brightness'; K = S / 'class/leds/kbd_backlight/brightness'; X = S / 'bus/iio/devices/iio:device4/in_illuminance_input'
level = lambda f=B: int(f.read_text() or 0)
def lux(v): t = X.with_name('.n'); t.write_text(f'{v}\n'); fd = os.open(X, os.O_WRONLY | os.O_CREAT, 0o644); os.pwrite(fd, f'{v:<18}\n'.encode(), 0); os.close(fd); t.unlink()
p = comp = None; before = real()
try:
    for f, m, v in ((B, 600, 210), (K, 255, 105)): f.parent.mkdir(parents=True); f.write_text(f'{v}\n'); (f.parent / 'max_brightness').write_text(f'{m}\n')
    X.parent.mkdir(parents=True); (X.parent / 'name').write_text('aop-sensors-als\n'); lux(150); ac = S / 'class/power_supply/macsmc-ac/online'; ac.parent.mkdir(parents=True); ac.write_text('0\n'); (TOP / 'home/.config').mkdir(parents=True)
    comp = sp.Popen([L.parent / 'load/lab/stack.sh', R], stdout=open(TOP / 'stack', 'w'), stderr=sp.STDOUT, start_new_session=True)
    if wait(lambda: (R / 'up').exists() and (R / 'up').stat().st_size, 20) is None: raise SystemExit('nested compositor did not start: ' + (TOP / 'stack').read_text()[-500:])
    _, sig, sock = (R / 'up').read_text().split(); assert (R / sock).is_socket()
    env = dict(PATH=os.environ['PATH'], HOME=str(TOP / 'home'), XDG_RUNTIME_DIR=str(R), WAYLAND_DISPLAY=str(R / sock), HYPRLAND_INSTANCE_SIGNATURE=sig, EYELINUX_LIGHT_ROOT=str(TOP / 'root'), EYELINUX_LIGHT_OUTPUT='LAB')
    ctl = lambda *a: sp.run(['hyprctl', *a], env=env, capture_output=True, text=True, timeout=5).stdout.strip()
    touch = lambda: sp.run(['wtype', '-k', 'Shift_L'], env=env, timeout=5)
    wakes = lambda: sum(int(l.split()[1]) for l in open(f'/proc/{p.pid}/status') if 'ctxt_switches' in l)
    log = open(TOP / 'log', 'w'); p = sp.Popen([L / 'eyelinux-light'], env=env, stdout=log, stderr=log); time.sleep(3)
    ok(p.poll() is None and level() == 210, 'starts beside ' + (ctl('version').splitlines() or ['?'])[0][:40]); touch()
    lux(3000); r = wait(lambda: level() > 400, 6); ok(r is not None and r < 4, f'bright light: at {level()} after {r or 99:.1f} s')
    time.sleep(1); print('      off:', ctl('dispatch', 'hl.dsp.dpms({ action = "off" })')); time.sleep(1); off = '"dpmsStatus": false' in ctl('-j', 'monitors'); w, was = wakes(), level(); lux(5); time.sleep(5); n = wakes() - w
    ok(off and level() == was and n <= 2, f'Hyprland switches the screen off: no write, {n} wake-ups in 5 s')
    ctl('dispatch', 'hl.dsp.dpms({ action = "on" })'); r = wait(lambda: level() < 200, 6); ok(r is not None, f'and on again in a dark room: follows, at {level()} after {r or 99:.1f} s')
    time.sleep(8); touch(); t = time.monotonic(); k = level(K); time.sleep(27); K.write_text('0\n'); (R / 'eyelinux-kbdlight.level').write_text(f'{k}\n'); time.sleep(63 - (time.monotonic() - t)); w, was = wakes(), level(); lux(3000); time.sleep(8); n = wakes() - w
    ok(level() == was and level(K) == 0 and n <= 2, f'nobody there for 60 s on battery: no write, {n} wake-ups in 8 s, keys stay dark')
    K.write_text(f'{k}\n'); (R / 'eyelinux-kbdlight.level').unlink(); touch(); r = wait(lambda: level() > 300, 6); ok(r is not None and r < 3, f'a key press in a bright room: follows within {r or 99:.1f} s'); r = wait(lambda: level(K) == 0, 12); ok(r is not None, f'then the keyboard light goes off after {r or 99:.0f} s')
    ctl('output', 'remove', 'LAB'); time.sleep(1); was = level(); lux(5); time.sleep(4); ok(level() == was and p.poll() is None, 'laptop screen switched off in the settings: no write, still running')
    os.killpg(comp.pid, signal.SIGTERM); ok(p.wait(8) == 1, 'Hyprland ends: so does the program, with 1')
finally:
    if p and p.poll() is None: p.terminate(); p.wait(5)
    if comp:
        try: os.killpg(comp.pid, signal.SIGTERM)
        except ProcessLookupError: pass
        try: comp.wait(8)
        except sp.TimeoutExpired: os.killpg(comp.pid, signal.SIGKILL)
    if bad and (TOP / 'log').exists(): print((TOP / 'log').read_text())
    shutil.rmtree(TOP, ignore_errors=True); shutil.rmtree(R, ignore_errors=True)
ok(real() == before, f'real screen level untouched: {before[0]}'); print('all passed' if not bad else 'FAILED'); sys.exit(bad > 0)
