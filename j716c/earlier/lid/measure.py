"""Read-only, one close/reopen cycle. No sleep requests or setting changes."""
import argparse
import json
from pathlib import Path
import statistics
import subprocess
import time

from gi.repository import Gio, GLib


BAT = Path('/sys/class/power_supply/macsmc-battery')
BACKLIGHT = Path('/sys/class/backlight/apple-panel-bl')
LINK = next(Path('/sys/class/drm').glob('card*-eDP-1'))
SERVICE = 'org.freedesktop.login1'


def read(folder, name):
    try:
        return (folder / name).read_text().strip()
    except OSError:
        return None


def status(*args):
    try:
        return subprocess.check_output(args, text=True, timeout=2).strip()
    except (OSError, subprocess.SubprocessError):
        return None


def desktop():
    try:
        monitors = json.loads(status('hyprctl', '-j', 'monitors') or '[]')
        dpms = next((m['dpmsStatus'] for m in monitors if m['name'] == 'eDP-1'), None)
    except (KeyError, ValueError):
        dpms = None
    return dpms, status('omarchy-shell', 'lock', 'isLocked')


def run(wait):
    bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
    def closed():
        return bus.call_sync(SERVICE, '/org/freedesktop/login1',
                             'org.freedesktop.DBus.Properties', 'Get',
                             GLib.Variant('(ss)', (SERVICE + '.Manager', 'LidClosed')),
                             GLib.VariantType.new('(v)'), Gio.DBusCallFlags.NONE, 1500, None).unpack()[0]

    def clock():
        return time.clock_gettime(time.CLOCK_BOOTTIME)

    begin = clock()
    if closed():
        raise SystemExit('Start with lid open')
    previous = close = opened = None
    watts = []
    next_power = next_desktop = 0
    while True:
        lid = closed()
        t = clock()-begin
        if lid and close is None:
            close = t
            next_power = 0
            suspend_start = clock() - time.monotonic()
        if close is not None and not lid and opened is None:
            opened = t
            inactive = max(0, clock() - time.monotonic() - suspend_start)
        panel = (lid, read(LINK, 'dpms'), read(LINK, 'enabled'),
                 read(BACKLIGHT, 'bl_power'), read(BACKLIGHT, 'actual_brightness'))
        if panel != previous:
            print(f'{t:.2f}s closed, DRM power, connector, backlight power code, brightness', *panel, flush=True)
            previous = panel
            next_desktop = t + .3
        if t >= next_desktop:
            print(f'{t:.2f}s Hyprland panel on, locked', *desktop(), flush=True)
            next_desktop = t + 10
        if t >= next_power:
            raw = read(BAT, 'power_now')
            discharging = read(BAT, 'status') == 'Discharging'
            if raw and discharging:
                power = abs(int(raw)) / 1e6
                if lid and t-close >= 10:
                    watts.append(power)
            else:
                power = None
            print(f'{t:.2f}s discharge W {power}, energy µWh', read(BAT, 'energy_now'),
                  'battery tenths °C', read(BAT, 'temp'), flush=True)
            next_power = t + (2 if lid else 10)
        if opened is not None and t-opened >= 3:
            print(f'Lid closed for {opened-close:.1f}s. Suspended clock time {inactive:.2f}s.')
            if len(watts) >= 4:
                print(f'Median discharge after first 10s {statistics.median(watts):.2f} W over {len(watts)} readings. Short sample only.')
            return
        if (close is None and t >= wait) or (close is not None and t-close > 180):
            raise SystemExit('No complete close/reopen observed in the measurement window.')
        time.sleep(.12 if close is None or t-close < 3 or opened else .5)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--wait', type=int, default=120, help='seconds to wait for lid close')
    run(parser.parse_args().wait)
