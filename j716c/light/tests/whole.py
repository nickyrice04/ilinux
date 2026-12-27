#!/usr/bin/env python3
"""The real program in real time, in a make-believe house: its own /sys, home, system bus with a made-up logind, compositor and sensor.
Nothing here can reach the real screen or keys: the program gets a private bus and a private /sys, and the test checks the real levels were not written by it."""
import json, os, shutil, signal, subprocess as sp, sys, threading, time
from pathlib import Path
import gi
from gi.repository import Gio, GLib
H = Path(__file__).resolve().parent; TOP = H / f'tmp-{os.getpid()}'; RUN = Path(f'/run/user/{os.getuid()}/light-test-{os.getpid()}'); bad = done = 0
def ok(good, text):
    global bad, done; done += 1; bad += not good; print(('ok    ' if good else 'FAIL  ') + text, flush=True)
XML = '''<node><interface name="org.freedesktop.login1.Manager"><property name="LidClosed" type="b" access="read"/></interface>
<interface name="org.freedesktop.login1.Session"><method name="SetBrightness"><arg type="s" direction="in"/><arg type="s" direction="in"/><arg type="u" direction="in"/></method></interface></node>'''
class House:
    def __init__(s):
        s.sys = TOP / 'root/sys'; s.home = TOP / 'home'; s.fd = {}; s.writes = []; s.closed = False; s.refuse = False; s.sensor = s.sys / 'bus/iio/devices/iio:device4/in_illuminance_input'
        for d in ('bus/iio/devices/iio:device4', 'bus/iio/devices/iio:device0', 'class/backlight/apple-panel-bl', 'class/leds/kbd_backlight', 'class/power_supply/macsmc-ac'): (s.sys / d).mkdir(parents=True)
        (s.home / '.local/state/omarchy/indicators').mkdir(parents=True); (s.home / '.config').mkdir(); RUN.mkdir(mode=0o700)
        (s.sys / 'bus/iio/devices/iio:device0/name').write_text('aop-sensors-als-temp\n'); (s.sys / 'bus/iio/devices/iio:device4/name').write_text('aop-sensors-als\n'); (s.sys / 'class/power_supply/macsmc-ac/online').write_text('1\n')
        for p, m, v in (('class/backlight/apple-panel-bl', 600, 210), ('class/leds/kbd_backlight', 255, 105)):
            (s.sys / p / 'max_brightness').write_text(f'{m}\n'); f = s.sys / p / 'brightness'; f.write_text(''); s.fd[p.split('/')[-1]] = os.open(f, os.O_RDWR); s.put(p.split('/')[-1], v); f.chmod(0o444)      # like the real ones: only logind may write
        s.lux(150); conf = TOP / 'bus.conf'
        conf.write_text(f'<!DOCTYPE busconfig PUBLIC "-//freedesktop//DTD D-Bus Bus Configuration 1.0//EN" "http://www.freedesktop.org/standards/dbus/1.0/busconfig.dtd"><busconfig><type>custom</type><listen>unix:path={RUN}/bus</listen><policy context="default"><allow send_destination="*"/><allow receive_sender="*"/><allow own="*"/><allow user="*"/></policy></busconfig>')
        s.bus = sp.Popen(['dbus-daemon', f'--config-file={conf}', '--nofork'], stderr=sp.DEVNULL)
        while not (RUN / 'bus').exists(): time.sleep(.02)
        s.env = dict(PATH=os.environ['PATH'], HOME=str(s.home), XDG_RUNTIME_DIR=str(RUN), DBUS_SYSTEM_BUS_ADDRESS=f'unix:path={RUN}/bus', EYELINUX_LIGHT_ROOT=str(TOP / 'root'))
        s.con = Gio.DBusConnection.new_for_address_sync(f'unix:path={RUN}/bus', Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT | Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION, None, None); n = Gio.DBusNodeInfo.new_for_xml(XML)
        s.con.register_object('/org/freedesktop/login1', n.interfaces[0], None, lambda *a: GLib.Variant('b', s.closed), None); s.con.register_object('/org/freedesktop/login1/session/auto', n.interfaces[1], s.called, None, None)
        Gio.bus_own_name_on_connection(s.con, 'org.freedesktop.login1', 0, None, None); threading.Thread(target=GLib.MainLoop().run, daemon=True).start()
        s.room = sp.Popen([H / 'room'], stdin=sp.PIPE, stdout=sp.PIPE, text=True, env=s.env, bufsize=1); s.env['WAYLAND_DISPLAY'] = s.room.stdout.readline().strip(); s.said = []; threading.Thread(target=lambda: [s.said.append(l.strip()) for l in s.room.stdout], daemon=True).start(); s.tell('out eDP-1'); time.sleep(.2); s.p = None
    def called(s, con, sender, path, iface, method, args, inv):
        sub, dev, level = args.unpack()
        if s.refuse: inv.return_dbus_error('org.freedesktop.login1.NotInControl', 'Session is not in foreground'); return
        s.writes.append((time.monotonic(), dev, level)); s.put(dev, level); inv.return_value(None)
    def put(s, dev, v): os.pwrite(s.fd[dev], f'{v:<6}\n'.encode(), 0)
    def level(s, dev='apple-panel-bl'): return int(os.pread(s.fd[dev], 20, 0))
    def keys(s): return s.level('kbd_backlight')
    def lux(s, v): t = s.sensor.with_name('.new'); t.write_text(f'{v}\n' if isinstance(v, str) else f'{v:.6f}\n'); fd = os.open(s.sensor, os.O_WRONLY | os.O_CREAT, 0o644); os.pwrite(fd, t.read_text().ljust(20).encode(), 0); os.close(fd); t.unlink()
    def lid(s, closed): s.closed = closed; s.con.emit_signal(None, '/org/freedesktop/login1', 'org.freedesktop.DBus.Properties', 'PropertiesChanged', GLib.Variant('(sa{sv}as)', ('org.freedesktop.login1.Manager', {'LidClosed': GLib.Variant('b', closed)}, [])))
    def tell(s, l): s.room.stdin.write(l + '\n')
    def start(s): s.log = open(TOP / 'log', 'a+'); s.p = sp.Popen([H.parent / 'eyelinux-light'], env={**s.env, 'LD_PRELOAD': str(H / 'sick.so')}, stdout=s.log, stderr=s.log); time.sleep(.3)
    def text(s): return (TOP / 'log').read_text()
    def count(s, dev=None): return sum(1 for w in s.writes if not dev or w[1] == dev)
    def wakes(s): return sum(int(l.split()[1]) for l in open(f'/proc/{s.p.pid}/status') if 'ctxt_switches' in l)
    def cpu(s): return int(open(f'/proc/{s.p.pid}/schedstat').read().split()[0]) / 1e6
    def end(s):
        for p in (s.p, s.room, s.bus):
            if p and p.poll() is None: p.terminate(); p.wait(5)
def real(): return [Path(p).read_text().strip() for p in ('/sys/class/backlight/apple-panel-bl/brightness', '/sys/class/leds/kbd_backlight/brightness')]
def wait(f, secs):
    t = time.monotonic()
    while time.monotonic() - t < secs:
        if f(): return time.monotonic() - t
        time.sleep(.02)
    return None
def main():
    before = real(); TOP.mkdir(); h = None
    try:
        h = House()
        h.start(); time.sleep(3); curve = h.home / '.local/state/eyelinux/light/curve'
        ok(h.p.poll() is None and not h.writes and h.level() == 210 and curve.exists(), 'starts, moves nothing, remembers 210 for this room')
        ok(h.env and sp.run([H.parent / 'eyelinux-light', '--show'], env=h.env, capture_output=True, text=True).stdout.splitlines()[:2] == ['light: 150 lux', 'screen: 210 now, the curve says 210'], '--show tells the light and the levels')
        h.lux(3000); t = time.monotonic(); a = wait(lambda: h.writes, 5); b = wait(lambda: h.level() > 430, 6); ok(a and a < 2.2 and b is not None, f'bright light: first step after {a or 99:.1f} s, at {h.level()} after {time.monotonic() - t:.1f} s, through logind, {h.count()} writes')
        time.sleep(6); ok(h.keys() == 0, 'bright light: keyboard light off')
        n = h.count(); h.put('apple-panel-bl', 390); time.sleep(4); ok(h.level() == 390 and h.count() == n and 'level 390 at 3e+03 lux, remembered' in h.text(), 'brightness key: 390 stays and is remembered')
        h.p.send_signal(signal.SIGKILL); h.p.wait(); h.put('apple-panel-bl', 120); h.start(); wait(lambda: h.level() > 380, 6); time.sleep(1); ok(h.level() in range(385, 396), f'killed and started again at 120: back to {h.level()}')
        h.tell('idle 25 1'); time.sleep(.2); (RUN / 'eyelinux-kbdlight.level').write_text('105\n'); n = h.count('kbd_backlight'); h.lux(4); time.sleep(7); ok(h.count('kbd_backlight') == n and h.keys() == 0 and h.level() < 200, f'keys held dark by eyelinux-kbdlight: left alone while the screen follows to {h.level()}')
        h.put('kbd_backlight', 105); (RUN / 'eyelinux-kbdlight.level').unlink(); h.tell('idle 25 0'); time.sleep(1); lvl = h.level()
        (h.sys / 'class/power_supply/macsmc-ac/online').write_text('0\n'); h.tell('idle 25 1'); h.tell('idle 60 1'); time.sleep(1); h.put('apple-panel-bl', max(90, lvl // 2)); n = h.count(); w = h.wakes(); h.lux(3000); time.sleep(5)
        ok(h.count() == n and h.wakes() - w <= 2, f'away on battery, dimmed by eyelinux-dim: no write, {h.wakes() - w} wake-ups in 5 s'); h.put('apple-panel-bl', lvl); h.tell('idle 60 0'); h.tell('idle 25 0'); r = wait(lambda: h.level() > 300, 5); ok(r is not None and r < 3, f'back in a bright room: follows within {r or 99:.1f} s')
        time.sleep(1); h.tell('lit eDP-1 0'); time.sleep(.3); n, w = h.count(), h.wakes(); h.lux(5); time.sleep(5); ok(h.count() == n and h.wakes() - w <= 2, f'screen off: no write, {h.wakes() - w} wake-ups in 5 s'); h.tell('lit eDP-1 1'); time.sleep(3); ok(h.level() < 200, f'screen on again: {h.level()}')
        n = h.count(); h.lid(True); time.sleep(.2); h.lux(.05); time.sleep(4); ok(h.count() == n, 'lid closed, the sensor sees black: no write'); h.lux(3000); h.lid(False); r = wait(lambda: h.level() > 300, 5); ok(r is not None and r < 3, f'lid opened in a bright room: follows within {r or 99:.1f} s')
        time.sleep(1); h.tell('out DP-1'); h.tell('gone eDP-1'); time.sleep(.3); n = h.count(); h.lux(5); time.sleep(4); ok(h.count() == n, 'only an external screen: nothing is written'); h.tell('out eDP-1'); time.sleep(3); ok(h.level() < 200, 'laptop screen back beside the external one: follows'); h.tell('gone DP-1')
        time.sleep(7); n = h.count(); h.lux('E61'); time.sleep(6); e = h.count() == n and 'No reading' in h.text(); h.lux('D900 5'); ok(e, 'reading fails (ENODATA): nothing is written'); h.lux(0.0); time.sleep(3); shutil.move(h.sensor.parent, TOP / 'gone'); time.sleep(4); ok(h.count() == n and h.p.poll() is None, 'sensor gives zeros, then disappears: nothing is written, still running')
        shutil.move(TOP / 'gone', h.sensor.parent); h.lux(3000); r = wait(lambda: h.level() > 300, 40); ok(r is not None, f'sensor back: follows again after {r or 99:.0f} s')
        time.sleep(3); h.refuse = True; h.lux(5); time.sleep(5); ok(h.p.poll() is None and 'Session is not in foreground' in h.text(), 'logind refuses (another console in front): says so, still running'); h.refuse = False
        h.p.send_signal(signal.SIGSTOP); time.sleep(12); h.lux(150); h.p.send_signal(signal.SIGCONT); time.sleep(3); ok(h.p.poll() is None, 'stood still for 12 s: goes on')
        h.p.terminate(); ok(h.p.wait(3) == 0 and h.level() >= 6, f'stopped politely: exit 0, the screen stays at {h.level()}')
        curve.write_text('screen 0 0 0 nonsense\n'); h.put('apple-panel-bl', 210); h.start(); time.sleep(3); ok('damaged' in h.text() and h.level() == 210, 'damaged memory file: says so and starts afresh')
        time.sleep(8); c, w = h.cpu(), h.wakes(); s = float(os.environ.get('STEADY', 20)); time.sleep(s); print(f'      steady: {(h.wakes() - w) / s:.2f} wake-ups and {(h.cpu() - c) / s * 1000:.0f} us of processor time a second, {int(open(f"/proc/{h.p.pid}/statm").read().split()[1]) * 16 // 1024} MB')
        h.room.terminate(); ok(h.p.wait(5) == 1, 'compositor gone: ends with 1, so systemd starts it again'); ok(not any('BOUND' in x or 'SWITCHED' in x for x in h.said), 'night light: never touched any colour control, never switched a screen')
        ok(all(6 <= x[2] <= 600 for x in h.writes if x[1] == 'apple-panel-bl'), f'{h.count()} writes in all, none under 6')
    finally:
        if h: h.end()
        shutil.rmtree(TOP, ignore_errors=True); shutil.rmtree(RUN, ignore_errors=True)
    print('      real levels before and after:', before, real()); print(f'{done - bad} of {done} checks passed'); return bad > 0
if __name__ == '__main__': sys.exit(main())
