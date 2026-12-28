#!/usr/bin/python3 -IB
"""Our own kernel (eye1) as the usual one, kernel 58 as the way back that needs nobody.

The loader's own default stays 58 and is never written. eye1 starts through the loader's one-time marker (aura-try), which the
loader spends before it loads eye1. Once a start of eye1 has lasted and has a desktop, this program arms the marker again for the
next start. So a start of eye1 that hangs, crashes or stays dark is followed by 58 by itself.
  start    the service, at every start (eyelinux-kernel.service)
  new      eye1 from the next start on      old     58 from the next start on      status   what runs, what starts next
Only the first six bytes of the marker change ("spent" / "armed", same length, in place): in the rehearsal with power cuts
(summit/kernel/research/vfat-rehearsal.md, SI) this never left a state in which the loader reads anything but the old or the new marker."""
import json, os, signal, stat, subprocess, sys, time
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE if (HERE / "ktrial").is_dir() else HERE.parent / "kt"))
from ktrial import aura, bootchain as bc, cli, engine as E, system as S
from ktrial.common import Refused, need, sha256

STATE, OWNER = "/var/lib/eyelinux-kernel", 1000
SURE = E.AURA_TRIAL_WATCHDOG_S + 22   # seconds: the loader's own timer has run out by now, so this start lasts
STEADY, TRIES = 10, 2                 # rounds of 2 s with a desktop; failed starts of eye1 in a row before 58 stays


class Choice:
    def __init__(self, system, plan, state):
        self.sys, self.plan, self.state, self.eng = system, plan, Path(state), E.Engine(system, plan, None)
        if system.live: self.eng.raw_esp = S.open_esp

    def get(self, name):
        try: return (self.state / name).read_text().strip()
        except OSError: return ""

    def put(self, name, text):
        self.state.mkdir(mode=0o755, exist_ok=True); tmp = self.state / (name + ".new")
        with open(tmp, "w") as f: f.write(text + "\n"); f.flush(); os.fsync(f.fileno())
        os.replace(tmp, self.state / name); d = os.open(self.state, os.O_RDONLY); os.fsync(d); os.close(d)

    def fails(self): return int((self.get("fails").split() or ["0"])[0])

    def next(self):
        """'new', 'old', or a sentence when the next start is neither."""
        s = aura.resolve(self.sys.efi)
        if s.kind == "trial" and s.measurements == self.plan["expect"]["measurements"]: return "new"
        if s.kind == "default" and s.measurements == self.plan["base"]["measurements"]: return "old"
        return s.summary()

    def why_not(self):
        """Everything that speaks against arming. Damage to 58 does not: then the next start had better not be 58 (old_is_damaged warns)."""
        p, plan, efi, bad = self.sys.probe, self.plan, self.sys.efi, []
        def want(ok, text):
            if not ok: bad.append(text)
        run = self.eng.running(); measured = {"trial": plan["expect"]["measurements"], "default": plan["base"]["measurements"]}.get(run)
        want(measured is not None and p.measurements() == measured, f"the running kernel is not one of the two, or was not started as planned ({p.uname()})")
        self.eng.flush()
        for path, w in self.eng._targets().items(): want(efi.digest_uncached(path) == w, f"/boot/efi/{path} is missing or changed")
        want(self.sys.root.kind(f"usr/lib/modules/{plan['release']}/modules.dep") == "file", f"the drivers of {plan['release']} are missing")
        names = [n for n in efi.listdir("") if n.casefold() in (bc.MARKER, E.AURA_PROXY)]
        want(names == [bc.MARKER], f"unexpected files for the loader: {names}")
        want(self.marker() in self.ours(), "the marker is not the one of this kernel")
        if self.eng.raw_esp is not None: bad += self.eng._raw_problems(self.eng._esp_paths(), must_exist=False)
        return bad

    def old_is_damaged(self):
        base = self.plan["base"]; files = {bc.DEFAULT_STAGE2: base["default_stage2_sha256"], **base["v10_files"]}
        bad = [f"/boot/efi/{p} of kernel 58 is missing or changed" for p, w in files.items() if (self.sys.efi.digest_uncached(p) or ("",))[0] != w]
        return bad + ([] if self.sys.root.kind(f"usr/lib/modules/{base['release']}/modules.dep") == "file" else [f"the drivers of {base['release']} are missing"])

    def marker(self): return self.sys.efi.read(bc.MARKER, limit=4096)
    def ours(self): return [self.plan["marker"][s].encode() for s in ("armed", "spent")]

    def flip(self, state):
        armed, spent = self.ours(); new, old = (armed, spent) if state == "armed" else (spent, armed)
        if self.marker() == new: return
        need(self.marker() == old and len(old) == len(new) and old[6:] == new[6:], "the marker is not the one of this kernel, nothing written")
        fd = os.open(self.sys.efi.path(bc.MARKER), os.O_RDWR | os.O_NOFOLLOW | os.O_CLOEXEC)
        try:
            st = os.fstat(fd); need(stat.S_ISREG(st.st_mode) and st.st_size == len(new) and os.pread(fd, 4096, 0) == old, "the marker changed, nothing written")
            need(os.pwrite(fd, new[:6], 0) == 6, "short write"); os.fsync(fd)
        finally: os.close(fd)
        self.eng.flush(); need(self.marker() == new, "the marker did not read back")

    def look(self, state):
        """Read the partition the way the loader does: one marker, on a 4 KiB block, and all files of eye1."""
        if self.eng.raw_esp is None: return
        fat, start = self.eng.raw_esp()
        try:
            found = [e for e in fat.entries(fat.root_cluster) if e.matches(bc.MARKER) and not e.is_dir]; need(len(found) == 1, "raw partition: not exactly one marker")
            off = fat.cluster_offset(found[0].cluster); need(off % 4096 == 0 and (start + off) % 4096 == 0, "raw partition: the marker is not on a 4 KiB block")
            need(fat.read_file(found[0]) == self.plan["marker"][state].encode(), "raw partition: the marker does not say what was written")
            for path, (digest, size) in self.eng._targets().items():
                data = fat.read_file(fat.lookup(path)); need(len(data) == size and sha256(data) == digest, f"raw partition: {path} is not complete")
        finally: fat.close()

    def arm(self):
        bad = self.why_not(); need(not bad, "; ".join(bad))
        self.flip("armed")
        try: need(self.next() == "new", f"the next start would be: {self.next()}"); self.look("armed")
        except (Refused, OSError, ValueError, KeyError, IndexError) as e: self.flip("spent"); raise Refused(f"taken back: {e}") from e
        self.eng.journal.append("armed", by="eyelinux-kernel", boot_id=self.sys.probe.value(E.BOOT_ID))

    def disarm(self):
        self.flip("spent"); self.look("spent"); need(self.next() == "old", f"the next start would be: {self.next()}")
        self.eng.journal.append("disarmed", by="eyelinux-kernel")


class World:
    """The running system, as far as the service needs it. Tests replace this class."""
    stop = False
    def uptime(self): return time.monotonic()   # does not count sleep
    def sleep(self, s): time.sleep(s)
    def _run(self, *c, t=20): return subprocess.run(c, capture_output=True, text=True, timeout=t, env={"PATH": "/usr/bin"}).stdout.strip()
    def desktop(self): return all(self._run("pgrep", "-u", str(OWNER), "-x", n) for n in ("Hyprland", "quickshell"))
    def someone(self): return self.desktop() or any(l.split()[2:3] not in ([], ["greeter"]) and "manager" not in l for l in self._run("loginctl", "list-sessions", "--no-legend").splitlines())
    def keep(self):
        """From here on systemd feeds the hardware watchdog, so the 15-minute return to 58 is off."""
        m = ("org.freedesktop.systemd1", "/org/freedesktop/systemd1", "org.freedesktop.systemd1.Manager", "RuntimeWatchdogUSec")
        if self._run("busctl", "get-property", *m) in ("t 0", "t 18446744073709551615"): subprocess.run(["/usr/bin/busctl", "set-property", *m, "t", str(bc.KEEP_WATCHDOG_USEC)], check=True, timeout=30)
    def tell(self, title, text):
        for _ in range(60):
            if self.stop or self.desktop(): break
            self.sleep(2)
        r = f"/run/user/{OWNER}"; self.sleep(5)
        try: self._run("runuser", "-u", self._run("id", "-nu", str(OWNER)), "--", "env", f"XDG_RUNTIME_DIR={r}", f"DBUS_SESSION_BUS_ADDRESS=unix:path={r}/bus", "notify-send", "-a", "Eyelinux", title, text)
        except (OSError, subprocess.SubprocessError): pass


def say(t): print(t, flush=True)


def try_arm(c, w):
    try:
        with cli.locked(c.sys): c.arm()
    except (Refused, OSError, subprocess.SubprocessError) as e:
        say(f"not armed, the next start is kernel 58: {e}"); w.tell("The next start uses the old kernel", "The new one could not be set up again. eyelinux-kernel shows why."); return 1
    say("armed: the next start is our own kernel again"); bad = c.old_is_damaged()
    if bad: say("WARNING: " + "; ".join(bad)); w.tell("The old kernel is damaged", "It could not take over if the new one failed. eyelinux-kernel shows what is wrong.")
    return 0


def start(c, w):
    run, boot = c.eng.running(), c.sys.probe.value(E.BOOT_ID) or "?"
    if c.get("want") != "new": say("kernel 58 was chosen, nothing to do" if run == "default" else "not chosen for the next start"); chosen = False
    else: chosen = True
    if run == "default":
        if not chosen: return 0
        if c.get("fails").split()[1:] != [boot]: c.put("fails", f"{c.fails() + 1} {boot}")   # once per start
        if c.fails() < TRIES:
            r = try_arm(c, w)
            if r == 0: w.tell("The old kernel is running this time", "The new one did not get through its last start. The next restart tries it again.")
            return r
        c.put("want", "old"); say(f"{c.fails()} starts of our own kernel in a row did not last: 58 stays"); w.tell("The old kernel stays for now", f"The new one failed {c.fails()} times in a row. To try it again: eyelinux-kernel new"); return 0
    if run != "trial": say("neither of the two kernels, nothing to do"); return 0
    kept, up, good = False, 0, False
    while True:
        if w.stop:   # an ordinary shutdown soon after the start: the desktop was up, so the start was good
            say("stopped before the start had proved itself" + (", but the desktop was up" if good else ""))
            if good and c.get("want") == "new": c.put("fails", "0"); return try_arm(c, w)
            return 0
        t = w.uptime()
        if not kept and t > SURE and w.someone(): w.keep(); kept = True; say("the start has lasted: the automatic return to 58 is off for this start")
        up = up + 1 if w.desktop() else 0; good = good or up >= STEADY
        if kept and up >= STEADY: break
        w.sleep(2 if t < 900 else 10)
    c.put("fails", "0")
    return try_arm(c, w) if c.get("want") == "new" else 0


def choose(c, what):
    with cli.locked(c.sys):
        if what == "new": c.arm(); c.put("fails", "0"); c.put("want", "new")
        else: c.put("want", "old"); c.disarm()
    status(c)


def status(c):
    names = {"new": f"our own ({c.plan['release']})", "old": f"the old one ({c.plan['base']['release']})"}; run = {"trial": "new", "default": "old"}.get(c.eng.running()); bad = c.why_not() + c.old_is_damaged(); n = c.next()
    say(f"Running:     {names.get(run, c.sys.probe.uname())}\nNext start:  {names.get(n, n)}\nUsual:       {'our own; the old one if a start fails' if c.get('want') == 'new' else 'the old one'}")
    if c.get("want") == "new" and n == "old": say("             Our own is set up again about 4 minutes after a start, or when you restart before that.")
    if c.fails(): say(f"Failed starts of our own kernel in a row: {c.fails()}")
    say("Both kernels are complete." if not bad else "PROBLEM: " + "; ".join(bad)); return 1 if bad else 0


def main(argv):
    what = argv[1] if len(argv) == 2 else ""
    if what not in ("start", "new", "old", "status"): print(__doc__); return 2
    need(os.geteuid() == 0 and sys.flags.isolated, "run as root through eyelinux-kernel"); bad = cli.live_code_ok(); need(not bad, "\n".join(bad))
    plan = E.check_plan(json.loads((HERE / "plan.json").read_text())); need(plan["tool_sha256"] == cli.tool_digest(), "the tool is not the one the plan was made with")
    need(S.efi_mount_ok(), "the boot partition is not mounted at /boot/efi"); os.umask(0o022); c = Choice(S.live(), plan, STATE)
    if what == "status": return status(c)
    if what != "start": choose(c, what); return 0
    w = World()
    def term(*_): w.stop = True
    signal.signal(signal.SIGTERM, term); return start(c, w)


if __name__ == "__main__":
    try: sys.exit(main(sys.argv))
    except (Refused, OSError, subprocess.SubprocessError) as e: print(f"eyelinux-kernel: {e}", file=sys.stderr); sys.exit(1)
