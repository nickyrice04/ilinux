"""One-shot telemetry only. Listen to logind, sampling once per minute while closed."""
import datetime, json, os, time
from pathlib import Path
from gi.repository import Gio, GLib
os.umask(0o077)
directory = Path(__file__).resolve().parent / "readings"
directory.mkdir(mode=0o700, exist_ok=True)
path = directory / time.strftime("closed-%Y%m%d-%H%M%S.jsonl")
battery = Path('/sys/class/power_supply/macsmc-battery')
panel = next(Path('/sys/class/drm').glob('card*-eDP-1'))
boot = lambda: time.clock_gettime(time.CLOCK_BOOTTIME)
def read(path):
    try:
        v = path.read_text().strip()
        return int(v) if v.lstrip('-').isdigit() else v
    except OSError:
        return None

bus = Gio.bus_get_sync(Gio.BusType.SYSTEM)
service = "org.freedesktop.login1"
manager = service + ".Manager"
obj = "/org/freedesktop/login1"
props = "org.freedesktop.DBus.Properties"
loop = GLib.MainLoop()
seen = None
started = boot()
def sample(event, state):
    now = boot()
    row = dict(event=event, closed=state, wall=datetime.datetime.now().astimezone().isoformat(timespec='milliseconds'),
               boot_s=round(now,3), mono_s=round(time.monotonic(),3),
               dpms=read(panel/'dpms'), brightness=read(Path('/sys/class/backlight/apple-panel-bl/actual_brightness')),
               ac=read(battery.parent/'macsmc-ac/online'))
    for key in "status capacity energy_now energy_full charge_now charge_full charge_counter voltage_now power_now temp".split():
        row[key] = read(battery/key)
    with path.open('a') as out:
        out.write(json.dumps(row, separators=(',',':'))+'\n')

def check(reason, state=None):
    global seen
    if state is None:
        try:
            state=bus.call_sync(service,obj,props,'Get',GLib.Variant('(ss)',(manager,'LidClosed')),GLib.VariantType.new('(v)'),Gio.DBusCallFlags.NONE,2000,None).unpack()[0]
        except GLib.Error:
            sample('lid-unknown',None)
            return True
    if seen is True and not state:
        sample('reopened', False)
        loop.quit()
        return False
    if state and not seen:
        sample('closed-at-start' if seen is None else 'closed', True)
        GLib.timeout_add(2200, settled)
    else:
        sample(reason, state)
    seen = state
    if not state and boot()-started>3600:
        loop.quit()
        return False
    return True

def settled():
    check('panel-check')
    return False

def change(conn, sender, object_path, interface, signal, params):
    name, changes, invalid = params.unpack()
    if name == manager and ('LidClosed' in changes or 'LidClosed' in invalid):
        check('switch', changes.get('LidClosed'))

bus.signal_subscribe(service,props,'PropertiesChanged',obj,manager,Gio.DBusSignalFlags.NONE,change)
check('baseline')
GLib.timeout_add_seconds(60,check,'sample')
loop.run()
