"""Started by live-room.sh. Reads the light sensor five times a second for 30 s while the owner covers and uncovers it."""
import atexit, glob, json, math, os, re, statistics as st, subprocess as sp, sys, time
from pathlib import Path
T = Path(os.environ.get('LIGHT_TEST') or '/'); OUT = Path(os.environ.get('LIGHT_OUT') or Path(__file__).resolve().parent / 'saved'); FAST = float(os.environ.get('LIGHT_SPEED', 1))
def irqs(): return sum(int(x) for l in open('/proc/interrupts') if 'mailbox-recv' in l for x in l.split()[1:] if x.isdigit())
log = sp.Popen(['journalctl', '-k', '-f', '-n', '0', '-o', 'cat'], stdout=sp.PIPE, stderr=sp.DEVNULL); atexit.register(log.kill); os.set_blocking(log.stdout.fileno(), False)
def kernel():       # new messages about the sensor's processor. "loaded" is the driver finding its calibration: expected
    return [l for l in (log.stdout.read() or b'').decode(errors='replace').splitlines() if re.search(r'aop|als\.|rtkit|SError', l, re.I) and 'loaded apple/aop-als-cal.bin' not in l]
names = [p for p in glob.glob(str(T / 'sys/bus/iio/devices/*/name')) if Path(p).read_text().strip() == 'aop-sensors-als']
if not names: sys.exit("The light sensor is not there.")
f = Path(names[0]).with_name('in_illuminance_input'); level = int((T / 'sys/class/backlight/apple-panel-bl/brightness').read_text())
def read():
    t = time.monotonic()
    try: v = float(f.read_text())
    except (OSError, ValueError) as e: return None, time.monotonic() - t, getattr(e, 'strerror', None) or str(e)
    return (v if math.isfinite(v) and v >= 0 else None), time.monotonic() - t, None
a = irqs(); time.sleep(3 / FAST); quiet = (irqs() - a) / 3 * FAST
v, first, why = read()
if v is None: time.sleep(5.5 / FAST); v, first, why = read()       # the driver looks for a new calibration every 5 s at most
if v is None: sys.exit(f"The light sensor gives no reading yet ({why}). Install the calibration first: ../mactrip/install.sh. Nothing was written.")
rows = []; failed = 0; b = irqs(); t0 = time.monotonic()
for n, text in enumerate(("Leave the sensor alone. It sits beside the camera", "Cover the top edge of the screen around the camera with your hand", "Take the hand away")):
    print(f"\n{text} (10 s)", flush=True); shown = 0
    while (t := time.monotonic() - t0) < (n + 1) * 10 / FAST:
        v, took, why = read(); failed = 0 if v is not None else failed + 1; rows.append((round(t * FAST, 2), n, v, round(took * 1e3, 1), why))
        if news := kernel(): sys.exit("Stopped, the kernel reported something: " + " / ".join(news) + "\nNothing was written.")
        if failed == 5: sys.exit(f"Stopped: five failed readings in a row ({why}). Nothing was written.")
        if t * FAST - shown >= 1: shown = t * FAST; print(f"  {'no reading' if v is None else f'{v:9.2f} lux'}", flush=True)
        time.sleep(max(0, .2 / FAST - took))
busy = (irqs() - b) / 30 * FAST
def part(n, a, b): return [r[2] for r in rows if r[1] == n and r[2] is not None and a <= r[0] - 10 * n <= b]
open_, covered, again = part(0, 1, 10), part(1, 4, 9), part(2, 4, 10); m = lambda v: st.median(v) if v else None
logs = [math.log10(max(x, .01)) for x in open_]; res = dict(at=time.time(), screen_level=level, open_lux=m(open_), covered_lux=m(covered), again_lux=m(again), noise_percent=round(100 * (10 ** st.pstdev(logs) - 1), 2) if logs else None, exact_zeros_covered=sum(x == 0 for x in covered), covered_readings=len(covered), failures=sum(r[2] is None for r in rows), first_reading_ms=round(first * 1e3), reading_ms=m([r[3] for r in rows]), wakeups_quiet=round(quiet, 1), wakeups_reading=round(busy, 1), rows=rows)
OUT.mkdir(exist_ok=True); (OUT / 'room.json').write_text(json.dumps(res)); print("\n" + "\n".join(f"{k}: {v}" for k, v in res.items() if k not in ('rows', 'at')))
o, c, r = res['open_lux'], res['covered_lux'], res['again_lux']
if None in (o, c, r) or not c * 3 < min(o, r): sys.exit("No clear difference between covered and open, so this says nothing about the curve. Try again in a lit room. No curve written.")
dark = min(3, max(.1, c)) if c <= 3 else .5; lines = [f"# From live-room.sh: {o:.4g} lux open, {c:.4g} covered, screen at {level}", f"dark_lux = {dark:.3g}"]
if 20 <= o <= 2000 and 90 <= level <= 450: lines += [f"room_lux = {o:.4g}", f"room_level = {level}"]
else: print("Room or screen level unusual for a middle point: keeping 210 at 150 lux.")
if res['exact_zeros_covered'] > len(covered) / 2: lines += ["zero_is_dark = 1"]
(OUT / 'ends.conf').write_text("\n".join(lines) + "\n"); print("\nsaved/ends.conf:\n  " + "\n  ".join(lines) + "\nNow run ./apply.sh")
