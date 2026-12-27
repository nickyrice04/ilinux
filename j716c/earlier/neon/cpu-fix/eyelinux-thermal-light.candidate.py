#!/usr/bin/python3
# SPDX-License-Identifier: MIT
"""CPU thermal manager for the J716c RAM session.

This kernel exposes the SoC hotspot the SMC computes (key TCMb) as a thermal zone with no trip
points, and no driver here runs the power-management processor that throttles the clusters
under macOS. Nothing would slow the CPU down when it gets hot. This daemon does: once a second
it reads TCMb and moves one ceiling for all three clusters down a step while the hotspot is
above die_high_c, back up a step after it has stayed below die_low_c for raise_after_s (two
steps a second while the hotspot is 15 C below that), and straight down to the safe ceiling at
die_hard_c. It never goes above the ceiling requested with ilinux-cpu (or ilinux.cpu=full on
the kernel command line), and it holds the safe ceiling if the sensor stops answering. When it
stops, for any reason, the safe ceiling is put back.

Fan assist (kit v9). Under Linux the SMC's own fan curve stayed far below what macOS asks for
under the same load (3,454 against 5,657 RPM in the v8 qualification), so the hotspot reached the
safe ceiling's 110 C. From fan_engage_c this daemon sets the fans' target itself, the way macOS's
controller behaves on this Mac: each second the target moves by fan_gain_rpm_per_c per degree
the hotspot is above (or below) fan_setpoint_c, rising at most fan_rise_rpm_s and falling at most
fan_fall_rpm_s, never below each fan's minimum or the speed the firmware had when the assist took
over. Both fans get the same share of their own maximum, as under macOS. Once the hotspot has
stayed below fan_release_c for fan_release_s and the target is back at its minimum, the fans go
back to the firmware, as they also do if the sensor stops answering and whenever this daemon
stops. The kernel hands them back at shutdown in any case.

Thresholds live in /etc/ilinux/thermal.json and are re-read every second.
State: /run/ilinux-cpu/thermal.json. Requests: /run/ilinux-cpu/request (kHz).
"""
import json
import os
from pathlib import Path
import signal
import sys
import syslog
import time

CONFIG = Path("/etc/ilinux/thermal.json")
RUN = Path("/run/ilinux-cpu")
REQUEST, STATE = RUN / "request", RUN / "thermal.json"
FULL_KHZ = 99999999
RESCAN_S = 5
# macOS on this Mac (26.6.2): the power-management processor's fast die loop holds each CPU
# cluster's hotspot at 110 C ("fast-die-loop-*-hs-target") and its sensors alarm at 125 C. Under
# five minutes of 18-thread load macOS let TCMb reach 108 C for about 40 s, before the fans
# (from 16 s) caught up, and held 102 C after that, without lowering the clocks. This controller
# is coarser (one step a second) and reads the SMC's computed hotspot rather than the
# processor's own sensors, so it keeps a margin: it steps down from 106 C (two steps a second
# from 108 C), back up at or below 102 C, and drops to the safe ceiling at 110 C.
#
# Fans, from the same macOS run: the first fan target (each fan's minimum) came at about 92 C,
# the target then climbed about 47 RPM a second while the hotspot was above 102 C, fell about 42
# RPM a second below 100 C, and settled near 4,000 RPM at 102 C. The fans stopped about two
# minutes after the load. The assist holds 100 C rather than 102 C so that the ceiling can rise
# again (at or below die_low_c) while the fans hold the hotspot. Its target may rise up to 300 RPM
# a second: in a two-node model fitted to that run, macOS's pace (about 47) leaves the hotspot
# above die_high_c for about 28 s of the first minute, and these settings for none (peak 105.8 C),
# settling at 100 C with the fans about 9% faster than macOS's at 102 C. All of this is a model;
# the values are re-read every second, so a session can tune them.
DEFAULTS = {"die_high_c": 106.0, "die_low_c": 102.0, "die_hard_c": 110.0, "raise_after_s": 3,
            "hard_hold_s": 10, "safe_mhz": 2100, "floor_mhz": 1344,
            "fan_assist": True, "fan_engage_c": 92.0, "fan_setpoint_c": 100.0, "fan_gain_rpm_per_c": 40.0,
            "fan_rise_rpm_s": 300.0, "fan_fall_rpm_s": 50.0, "fan_release_c": 85.0, "fan_release_s": 30}
FAN_WRITE_STEP_RPM = 10  # smaller target changes are not sent to the SMC


def read(path, default=None):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def valid(key, value):
    """A setting from the file is used only if it is known and has the default's kind."""
    if key not in DEFAULTS:
        return False
    if isinstance(DEFAULTS[key], bool):
        return isinstance(value, bool)
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def config():
    values = dict(DEFAULTS)
    try:
        values.update({k: v for k, v in json.loads(CONFIG.read_text()).items() if valid(k, v)})
    except (OSError, ValueError, AttributeError):
        pass
    return values


def die_sensor():
    """Path of the SoC hotspot input: the hwmon channel labelled TCMb, else the die zone."""
    for label in sorted(Path("/sys/class/hwmon").glob("hwmon*/temp*_label")):
        if "tcmb" in (read(label) or "").lower():
            return label.with_name(label.name.replace("_label", "_input"))
    for zone in sorted(Path("/sys/class/thermal").glob("thermal_zone*")):
        if "soc_die" in (read(zone / "type") or ""):
            return zone / "temp"
    return None


def fans():
    found = []
    for hw in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        for path in sorted(hw.glob("fan*_input")):
            value = read(path)
            if value is not None and value.lstrip("-").isdigit():
                found.append(int(value))
    return found


def number(path):
    value = read(path)
    return int(value) if value is not None and value.lstrip("-").isdigit() else None


def fan_channels():
    """hwmon prefixes (e.g. .../hwmon3/fan1) of the SMC fans whose target this kernel lets root set."""
    for hw in sorted(Path("/sys/class/hwmon").glob("hwmon*")):
        if read(hw / "name") != "macsmc_hwmon":
            continue
        found = []
        for target in sorted(hw.glob("fan*_target")):
            prefix = hw / target.name[:-len("_target")]
            try:
                writable = target.stat().st_mode & 0o200
            except OSError:
                continue
            if writable and all(Path(f"{prefix}_{part}").exists() for part in ("input", "min", "max")):
                found.append(prefix)
        return found
    return []


def fan_targets(level, mins, maxes):
    """Each fan's target in RPM for a share of its maximum."""
    return [int(round(min(top, max(low, level * top)))) for low, top in zip(mins, maxes)]


def fan_decide(t, engaged, level, calm, floor, cfg, mins, maxes, actual):
    """One fan-assist step: (engaged, level, calm seconds, floor, event or None).

    level is the share of each fan's maximum the assist asks for; floor the lowest share it may
    ask for while engaged (each fan's minimum, or the firmware's speed when the assist took over).
    t is the hotspot in degrees C, or None when the sensor stopped answering.
    """
    lowest = max(low / top for low, top in zip(mins, maxes))
    if t is None:
        return False, 0.0, 0, 0.0, ("release-sensor" if engaged else None)
    if not engaged:
        if t < cfg["fan_engage_c"]:
            return False, 0.0, 0, 0.0, None
        floor = min(1.0, max([lowest] + [now / top for now, top in zip(actual, maxes)]))
        return True, (1.0 if t >= cfg["die_hard_c"] else floor), 0, floor, "engage"
    rate = cfg["fan_gain_rpm_per_c"] * (t - cfg["fan_setpoint_c"])
    rate = max(-cfg["fan_fall_rpm_s"], min(cfg["fan_rise_rpm_s"], rate))
    level = min(1.0, max(floor, level + rate / maxes[0]))
    if t >= cfg["die_hard_c"]:
        level = 1.0  # at the safe ceiling's limit the fans go straight to their maximum
    calm = calm + 1 if t < cfg["fan_release_c"] else 0
    if calm >= cfg["fan_release_s"] and level <= floor + 1e-9:
        return False, 0.0, 0, 0.0, "release"
    return True, level, calm, floor, None


def release_fans(channels=None):
    """Hand every settable fan back to the firmware (0 asks the driver for automatic mode)."""
    released = True
    for prefix in fan_channels() if channels is None else channels:
        try:
            Path(f"{prefix}_target").write_text("0")
        except OSError:
            released = False
    return released


class FanAssist:
    """The fan assist's state across seconds. status: off, no settable fans, idle, engaged, no fan
    range, or unavailable: ... (the SMC refused a target; the fans stay with the firmware)."""

    def __init__(self):
        self.channels, self.engaged, self.level, self.calm, self.floor = [], False, 0.0, 0, 0.0
        self.written, self.status, self.engagements = {}, "no settable fans", 0

    def scan(self):
        if not self.engaged:
            self.channels = fan_channels()

    def step(self, t, cfg):
        """Advance one second; returns an event to log or None."""
        if self.status.startswith("unavailable"):
            return None
        if not cfg["fan_assist"] or not self.channels:
            event = "release-config" if self.engaged else None
            if self.engaged:
                self.stop()
            self.status = "off" if not cfg["fan_assist"] else "no settable fans"
            return event
        mins = [number(f"{p}_min") for p in self.channels]
        maxes = [number(f"{p}_max") for p in self.channels]
        actual = [number(f"{p}_input") or 0 for p in self.channels]
        if any(v is None or v <= 0 for v in mins + maxes) or any(lo > hi for lo, hi in zip(mins, maxes)):
            event = "release-range" if self.engaged else None
            if self.engaged:
                self.stop()
            self.status = "no fan range"
            return event
        self.engaged, self.level, self.calm, self.floor, event = fan_decide(
            t, self.engaged, self.level, self.calm, self.floor, cfg, mins, maxes, actual)
        if not self.engaged:
            if event:
                self.stop()
            self.status = "idle"
            return event
        if event == "engage":
            self.engagements += 1
        for prefix, rpm in zip(self.channels, fan_targets(self.level, mins, maxes)):
            if abs(self.written.get(prefix, -FAN_WRITE_STEP_RPM) - rpm) >= FAN_WRITE_STEP_RPM:
                try:
                    Path(f"{prefix}_target").write_text(str(rpm))
                    self.written[prefix] = rpm
                except OSError as error:
                    self.stop()
                    self.status = f"unavailable: {prefix.name}_target refused ({error.strerror or error})"
                    return "unavailable"
        self.status = "engaged"
        return event

    def stop(self):
        release_fans(self.channels)
        self.engaged, self.level, self.calm, self.floor, self.written = False, 0.0, 0, 0.0, {}

    def state(self):
        return {"status": self.status, "engaged": self.engaged, "level": round(self.level, 3),
                "targets_rpm": [self.written.get(p) for p in self.channels] if self.engaged else [],
                "engagements": self.engagements, "fans": [p.name for p in self.channels]}


def policies():
    return sorted(Path("/sys/devices/system/cpu/cpufreq").glob("policy*"))


def steps(policy_paths, floor_khz):
    """Every frequency any cluster offers, from the floor up: the ceiling moves through these."""
    found = set()
    for p in policy_paths:
        for word in (read(p / "scaling_available_frequencies", "") or "").split():
            if word.isdigit() and int(word) >= floor_khz:
                found.add(int(word))
        top = read(p / "cpuinfo_max_freq")
        if top and top.isdigit():
            found.add(int(top))
    return sorted(found)


def decide(t, cap, requested, ladder, cfg, cool, hold_until, now):
    """One control step: (new cap kHz, cool count, hold-until time, thermal event or None).

    t is the hotspot in degrees C, or None when the sensor stopped answering. The cap moves on
    the ladder, never above the requested ceiling and never below the ladder's first step.
    """
    safe = max([s for s in ladder if s <= cfg["safe_mhz"] * 1000] or ladder[:1])
    allowed = max([s for s in ladder if s <= requested] or ladder[:1])
    index = max([i for i, s in enumerate(ladder) if s <= cap] or [0])
    event = None
    if t is None:
        target, cool, event = min(cap, safe), 0, "sensor-lost"
    elif t >= cfg["die_hard_c"]:
        target, cool, hold_until, event = min(cap, safe), 0, now + cfg["hard_hold_s"], "hard"
    elif t >= cfg["die_high_c"]:
        drop = 2 if t >= cfg["die_high_c"] + 2 else 1
        target, cool = ladder[max(0, index - drop)], 0
        event = "down" if target < cap else None
    elif t <= cfg["die_low_c"] and now >= hold_until:
        cool += 1
        target = cap
        cold = t <= cfg["die_low_c"] - 15
        if cool >= (1 if cold else cfg["raise_after_s"]):
            up = [s for s in ladder[index + 1:index + (3 if cold else 2)] if s <= allowed]
            if up:
                target, cool, event = up[-1], 0, "up"
    else:
        target, cool = cap, 0
    return min(target, allowed), cool, hold_until, event


def apply(policy_paths, cap):
    for p in policy_paths:
        offered = [int(w) for w in (read(p / "scaling_available_frequencies", "") or "").split() if w.isdigit()]
        top = int(read(p / "cpuinfo_max_freq", "0") or 0)
        offered = sorted(set(offered + ([top] if top else [])))
        chosen = max([f for f in offered if f <= cap] or offered[:1] or [cap])
        if read(p / "scaling_max_freq") != str(chosen):
            try:
                (p / "scaling_max_freq").write_text(str(chosen))
            except OSError:
                pass


def initial_request(safe_khz):
    """Without a request file: the safe ceiling, or full when the kernel command line asks."""
    words = (read("/proc/cmdline", "") or "").split()
    return FULL_KHZ if "ilinux.cpu=full" in words else safe_khz


def restore_safe():
    """Put every cluster back at the safe ceiling and the fans back with the firmware (also run
    by the unit after any stop)."""
    paths = policies()
    if paths:
        apply(paths, config()["safe_mhz"] * 1000)
    release_fans()


def stop(signum, frame):
    raise SystemExit(0)


def main():
    if os.geteuid() != 0:
        print("thermald must run as root", file=sys.stderr)
        return 1
    if sys.argv[1:] == ["--restore-safe"]:
        restore_safe()
        return 0
    signal.signal(signal.SIGTERM, stop)
    syslog.openlog("ilinux-thermald")
    try:
        run()
    finally:
        restore_safe()
        syslog.syslog("stopped: safe ceiling restored, fans back with the firmware")


def run():
    RUN.mkdir(mode=0o755, exist_ok=True)
    cfg = config()
    safe_khz = cfg["safe_mhz"] * 1000
    first_request = initial_request(safe_khz)
    paths, sensor, ladder, scanned = [], None, [safe_khz], -RESCAN_S
    cap = safe_khz
    cool, hold_until, misses, events, last, last_event = 0, 0.0, 0, {}, None, None
    assist, fan_scanned = FanAssist(), -RESCAN_S
    while True:
        now = time.monotonic()
        cfg = config()
        safe_khz = cfg["safe_mhz"] * 1000
        # The frequency driver and the SMC sensors are modules: keep looking until both answer.
        if (not paths or sensor is None or misses >= 3) and now - scanned >= RESCAN_S:
            scanned = now
            found_paths, found_sensor = policies(), die_sensor()
            if found_paths != paths:
                paths = found_paths
                ladder = steps(paths, cfg["floor_mhz"] * 1000) or [safe_khz]
                cap = max([s for s in ladder if s <= safe_khz] or ladder[:1])
                syslog.syslog(f"{len(paths)} CPU frequency policies, {len(ladder)} ceiling steps"
                              if paths else "no CPU frequency driver yet")
            if found_sensor != sensor:
                sensor, misses = found_sensor, 0
                syslog.syslog(f"SoC hotspot sensor: {sensor}" if sensor
                              else "no SoC hotspot sensor yet: holding the safe ceiling")
        if not assist.channels and now - fan_scanned >= RESCAN_S:
            fan_scanned = now
            assist.scan()
            if assist.channels:
                syslog.syslog("fan assist: " + ", ".join(p.name for p in assist.channels) + " settable")
        try:
            requested = int(read(REQUEST, str(first_request)) or first_request)
        except ValueError:
            requested = safe_khz
        t = None
        if sensor is None:
            requested = min(requested, safe_khz)  # without the hotspot, never above the safe ceiling
            judged = 0.0
        else:
            raw = read(sensor)
            if raw and raw.lstrip("-").isdigit():
                t, last, misses = int(raw) / 1000, int(raw) / 1000, 0
            else:
                misses += 1
            judged = t if t is not None else (last if misses < 3 else None)
        requested = ey_light(REQUEST,requested,paths,t)
        new, cool, hold_until, event = decide(judged, cap, requested, ladder, cfg, cool, hold_until, now)
        if event:
            events[event] = events.get(event, 0) + 1
            if new != cap or event != last_event:
                syslog.syslog(f"{event}: hotspot {t if t is not None else 'unreadable'} C, "
                              f"ceiling {cap // 1000} -> {new // 1000} MHz (requested {requested // 1000})")
        last_event = event
        cap = new
        if paths:
            apply(paths, cap)
        fan_event = assist.step(judged if sensor is not None else None, cfg)
        if fan_event:
            events["fan-" + fan_event] = events.get("fan-" + fan_event, 0) + 1
            syslog.syslog(f"fan assist {fan_event}: hotspot {t if t is not None else 'unreadable'} C, "
                          f"{assist.status}, targets {assist.state()['targets_rpm']} RPM")
        state = {"t": round(time.time(), 1), "die_c": t, "cap_khz": cap, "requested_khz": requested,
                 "fans_rpm": fans(), "fan_assist": assist.state(), "events": events,
                 "sensor": str(sensor) if sensor else None, "config": cfg}
        tmp = STATE.with_suffix(".tmp")
        tmp.write_text(json.dumps(state) + "\n")
        tmp.replace(STATE)
        ey_wake.before_next(REQUEST, requested, cap, t,
            cfg==DEFAULTS and not assist.engaged and assist.status=='idle' and
            not any(events.get(k) for k in ('sensor-lost','down','hard')) and
            time.monotonic()>=hold_until)


# SPDX-License-Identifier: MIT
"""Shorten a cool wait on a verified automatic CPU request. Never set a hardware value."""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import select
import stat
import sys
import time

EY_VENDOR = Path('/usr/local/lib/ilinux/thermald')
EY_HASH = 'e838d27ca5bfce5dbda20e6e0cd12d9fdfd300f5848f05045a1aa5f107805413'
EY_CONTROL = Path('/var/lib/eyelinux-response/active')
EY_OWN = Path('/run/eyelinux-cpu/owned')
EY_POWER = Path('/sys/class/power_supply/macsmc-ac/online')
EY_PANEL = Path('/sys/class/backlight/apple-panel-bl/actual_brightness')
EY_HIGH = (2304000,2652000,2964000)
EY_BASE = 2100000
EY_INTERVAL = .10

def ey_original():
    """On another build, use the installed manager exactly as shipped."""
    if (os.uname().release!='7.3.0-1-58-ARCH' or
        hashlib.sha256(EY_VENDOR.read_bytes()).hexdigest()!=EY_HASH):
        os.execv(str(EY_VENDOR),[str(EY_VENDOR),*sys.argv[1:]])

def ey_enabled():
    fd = os.open(EY_CONTROL,os.O_RDONLY|os.O_NONBLOCK|os.O_CLOEXEC|os.O_NOFOLLOW)
    try:
        m = os.fstat(fd)
        return (m.st_uid==1000 and stat.S_ISREG(m.st_mode) and m.st_nlink==1 and
                not m.st_mode&0o022 and os.read(fd,2)==b'1')
    finally:
        os.close(fd)

def ey_guarded(request, value):
    if value not in EY_HIGH:
        return False
    owner = json.loads(EY_OWN.read_bytes())
    return (owner['from']==[value, request.stat().st_mtime_ns] or owner['pending']==value) and (
            EY_POWER.read_bytes().strip()==b'1' and int(EY_PANEL.read_bytes())>0)

# A short, root-written authorization accompanies only the one-thread requests.
EY_LIGHT = (3240000,3696000,4044000,4308000,4608000)
EY_RECEIPT = Path('/run/eyelinux-cpu/light-ok')
EY_HIGH = EY_HIGH + EY_LIGHT

# Independent fail-closed detector for sustained scaling_min_freq elevation.
EY_FLOOR_IDLE = 300000
EY_FLOOR_MAX = 5000000
EY_FLOOR_STREAK = 4
EY_FLOOR_SPAN_S = .175
EY_FLOOR_GAP_S = .30
EY_FLOOR_WINDOW_S = .60
EY_FLOOR_MAX_VOTES = 6
EY_FLOOR_HOLD_S = .50

class FloorGuard:
    """Distinguish brief kernel floor pulses (~20-37 ms) from sustained floor pressure."""
    def __init__(self,streak_limit=EY_FLOOR_STREAK,span_s=EY_FLOOR_SPAN_S,
                 gap_s=EY_FLOOR_GAP_S,window_s=EY_FLOOR_WINDOW_S,
                 max_votes=EY_FLOOR_MAX_VOTES,hold_s=EY_FLOOR_HOLD_S):
        self.streak_limit=streak_limit
        self.span_s=span_s
        self.gap_s=gap_s
        self.window_s=window_s
        self.max_votes=max_votes
        self.hold_s=hold_s
        self.streak=0
        self.first_seen=None
        self.last_seen=None
        self.last_now=None
        self.recent=[]
        self.hold_until=0.

    def sustained(self,now,paths):
        if self.last_now is not None and now<self.last_now:
            self.hold_until=max(self.hold_until,now+self.hold_s)
            return True
        self.last_now=now
        cutoff=now-self.window_s
        self.recent=[t for t in self.recent if t>=cutoff]
        if len(paths)!=3:
            self.hold_until=max(self.hold_until,now+self.hold_s)
            return True
        vals=tuple(int((p/'scaling_min_freq').read_bytes()) for p in paths)
        if not all(EY_FLOOR_IDLE<=v<=EY_FLOOR_MAX for v in vals):
            self.hold_until=max(self.hold_until,now+self.hold_s)
            return True
        if all(v==EY_FLOOR_IDLE for v in vals):
            self.streak=0
            self.first_seen=None
            return now<self.hold_until
        if self.first_seen is None or self.last_seen is None or now-self.last_seen>self.gap_s:
            self.streak=1
            self.first_seen=now
        else:
            self.streak+=1
        self.last_seen=now
        self.recent.append(now)
        if ((self.streak>=self.streak_limit and now-self.first_seen>=self.span_s) or
                len(self.recent)>=self.max_votes or now<self.hold_until):
            self.hold_until=max(self.hold_until,now+self.hold_s)
            return True
        return False

ey_floor = FloorGuard()

def ey_light(request,value,paths,temp):
    if value not in EY_LIGHT:
        return value
    try:
        # Leave independent administrator requests alone. Our existing root-only
        # ownership record covers both the pending write and the completed write.
        if not EY_OWN.exists():
            return value
        owner=json.loads(EY_OWN.read_bytes())
        if owner['from']!=[value,request.stat().st_mtime_ns] and owner['pending']!=value:
            return value
        if temp is None or not 1<temp<66 or not ey_enabled() or not ey_guarded(request,value):
            return EY_BASE
        stamp,sent,started=json.loads(EY_RECEIPT.read_bytes())
        now=time.clock_gettime(time.CLOCK_BOOTTIME)
        if not (value==stamp and started<=sent and 0<=now-sent<.35 and 0<=now-started<7.1):
            return EY_BASE
        if ey_floor.sustained(now,paths):
            return EY_BASE
        return value
    except (OSError,ValueError,KeyError,TypeError,AttributeError,OverflowError):
        return EY_BASE

class EarlyWake:
    def __init__(self):
        self.fd = None

    def close(self):
        fd,self.fd = self.fd,None
        if fd is not None:
            os.close(fd)

    def watch(self, request):
        if self.fd is not None:
            return
        libc = ctypes.CDLL(None)
        fd = libc.inotify_init1(os.O_NONBLOCK|os.O_CLOEXEC)
        if fd<0:
            raise OSError('no notification descriptor')
        # IN_MODIFY only. One ordinary one-second cycle remains the backstop.
        if libc.inotify_add_watch(fd,os.fsencode(request),2)<0:
            os.close(fd)
            raise OSError('no notification watch')
        self.fd = fd

    def before_next(self,request,requested,cap,temp,eligible):
        start = time.monotonic()
        wait = 1.
        try:
            if eligible and temp is not None and 1<temp<72 and ey_enabled():
                self.watch(request)
                # Check after subscribing so a request made during setup is never lost.
                # Drain an older notification without sleeping through the next change.
                while time.monotonic()<start+1:
                    current = int(request.read_bytes())
                    if current!=requested:
                        if ey_guarded(request,current) or (requested in EY_HIGH and current==EY_BASE):
                            wait = .065 if current in EY_LIGHT or requested in EY_LIGHT else EY_INTERVAL
                        break
                    if (cap<requested or requested in EY_LIGHT) and ey_guarded(request,requested):
                        wait = .065 if requested in EY_LIGHT else EY_INTERVAL
                        break
                    if not select.select([self.fd],[],[],max(0,start+1.-time.monotonic()))[0]:
                        break
                    os.read(self.fd,4096)
        except (OSError,ValueError,TypeError,KeyError,OverflowError,AttributeError):
            # A missed hint can add latency. It cannot suppress a normal control iteration.
            self.close()
        time.sleep(max(0,start+wait-time.monotonic()))

ey_wake = EarlyWake()


if __name__ == "__main__":
    ey_original()
    sys.exit(main())
