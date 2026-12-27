#!/usr/bin/env python3
"""Replay the battery dimmer against Hyprland's idle timers, offline.

The rules are not copied by hand. The functions in dim/policy.h, the two event
handlers in dim/dim.c and the idle code in IdleNotify.cpp are translated from
the source text each time this runs. Hand-written parts are the clock, the
dimmer's poll loop, the lock timer and the outside world. need() stops the run
if the source lines those parts stand for have changed.
"""
import heapq
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
HYPR = ROOT / "summit/cutout/lab/hypr/src"
FULL, DIM_AFTER, LOCK_AFTER, BLANK_AFTER = 240, 90_000, 300_000, 5_000

# ---- a small translator for the few C statements these functions use ----


def function(text, signature):
    """Return the body of one function, braces included."""
    at = text.index(signature)
    start = text.index("{", at)
    return text[start:closing(text, start) + 1]


def closing(text, at):
    pairs, depth, i = {"{": "}", "(": ")"}, 0, at
    opener, closer = text[at], pairs[text[at]]
    while True:
        if text[i] == '"':
            i = re.compile(r'"(?:\\.|[^"\\])*"').match(text, i).end()
            continue
        depth += (text[i] == opener) - (text[i] == closer)
        if not depth:
            return i
        i += 1


def expression(code, members=()):
    parts = re.split(r'("(?:\\.|[^"\\])*")', code)
    for i in range(0, len(parts), 2):
        p = parts[i].replace("PROTO::idle->", "PROTO.").replace("std::nullopt", "None")
        p = p.replace("std::chrono::milliseconds", "").replace("->", ".")
        p = p.replace("&&", " and ").replace("||", " or ")
        p = re.sub(r"!(?!=)", " not ", p)
        p = re.sub(r"(?<=[(,])\s*&\s*(?=\w)", "", p)
        p = re.sub(r"\bNULL\b", "None", p).replace("/", "//")
        p = re.sub(r"\btrue\b", "True", p)
        p = re.sub(r"\bfalse\b", "False", p)
        for name in members:
            p = re.sub(rf"(?<![.\w]){name}\b", f"self.{name}", p)
        parts[i] = p
    return "".join(parts).strip()


def block(text, members=()):
    text = re.sub(r'//[^\n]*', "", text)
    out = []

    def skip(i):
        while i < len(text) and text[i].isspace():
            i += 1
        return i

    def statement(i, pad):
        i = skip(i)
        if text[i] == "{":
            end, i, empty = closing(text, i), skip(i + 1), True
            while i < end:
                i, empty = skip(statement(i, pad)), False
            if empty:
                out.append(pad + "pass")
            return end + 1
        word = re.compile(r"if|for|else").match(text, i)
        if word and word[0] in ("if", "for"):
            a = text.index("(", i)
            b = closing(text, a)
            head = text[a + 1:b]
            if word[0] == "for":
                loop = re.fullmatch(r"auto const& (\w+) : (\w+)", head)
                out.append(f"{pad}for {loop[1]} in {expression(loop[2], members)}:")
            else:
                out.append(f"{pad}if {expression(head, members)}:")
            i = statement(b + 1, pad + " ")
            j = skip(i)
            if text.startswith("else", j):
                out.append(pad + "else:")
                i = statement(j + 4, pad + " ")
            return i
        end = i
        while text[end] != ";":
            end = closing(text, end) + 1 if text[end] == "(" else end + 1
        line = " ".join(text[i:end].split())
        line = re.sub(r"^(?:const )?(?:struct )?(?:int|char|app)\s*\*?\s*(?=\w+ =)", "", line)
        out.append(pad + ("pass" if line.startswith("(void)") else expression(line, members)))
        return end + 1

    statement(0, " ")
    return "\n".join(out)


def need(text, *snippets):
    flat = " ".join(text.split())
    for s in snippets:
        if s not in flat:
            raise SystemExit(f"Source changed, model no longer matches: {s}")


def patched(text, patch):
    """Apply a one-file unified diff exactly. No fuzz."""
    lines, at, shift = text.splitlines(), None, 0
    for row in patch.splitlines():
        if row.startswith(("---", "+++")):
            continue
        if row.startswith("@@"):
            at = int(re.match(r"@@ -(\d+)", row)[1]) - 1 + shift
        elif row[:1] == "+":
            lines.insert(at, row[1:])
            at, shift = at + 1, shift + 1
        else:
            if lines[at] != row[1:]:
                raise SystemExit(f"Patch does not apply at line {at + 1}")
            if row[:1] == "-":
                del lines[at]
                shift -= 1
            else:
                at += 1
    return "\n".join(lines) + "\n"


# ---- sources ----

POLICY = (ROOT / "dim/policy.h").read_text()
DIM = (ROOT / "dim/dim.c").read_text()
NOTIFY = (HYPR / "protocols/IdleNotify.cpp").read_text()
INHIBIT = (HYPR / "managers/input/IdleInhibitor.cpp").read_text()
GUARD = (HERE / "hyprland-idle-guard.patch").read_text()

need(DIM, "a->policy.target ? 1000 : -1",
     "if (a->idle) check_level(&a->policy); else if (a->policy.target) restore(&a->policy);",
     "ext_idle_notifier_v1_get_idle_notification(a->notifier, seconds * 1000, a->seat)",
     "static bool battery(void) { return number(AC) == 0; }")
need(NOTIFY, "g_pEventLoopManager->addTimer(m_timer); update();")
need(INHIBIT, "} PROTO::idle->setInhibit(false); }")
for path in ("desktop/state/FocusState.cpp", "desktop/view/Window.cpp",
             "managers/fullscreen/FullscreenController.cpp"):
    need((HYPR / path).read_text(), "g_pInputManager->recheckIdleInhibitorStatus();")


class Obj:
    def __init__(self, **kw):
        self.__dict__.update(kw)


def compositor(source):
    """Build the two idle classes from C++ text."""
    env = {"PROTO": None}

    def method(cls, name, args):
        # update() without arguments only forwards to update(0).
        sig = f"void {cls}::{name}({args})"
        names = [a.split()[-1] for a in args.split(",") if a]
        members = ["m_\\w+", "isInhibited"]
        body = function(source, sig)
        body = re.sub(r"(?<![.>\w])(reset|onTimerFired)\(\)", r"m_self->\1()", body)
        body = block(body, [])
        body = re.sub(r"(?<![.\w])m_self\.", "self.", body)
        body = re.sub(r"(?<![.\w])(m_\w+|isInhibited)\b", r"self.\1", body)
        scope = {}
        exec(f"def {name}({', '.join(['self'] + names)}):\n{body}", env, scope)
        return scope[name]

    need(source, "void CExtIdleNotification::update() { update(0); }")
    note = type("Notification", (), {
        "reset": method("CExtIdleNotification", "reset", ""),
        "onTimerFired": method("CExtIdleNotification", "onTimerFired", ""),
        "inhibitorsAreObeyed": lambda self: self.m_obeyInhibitors})
    timed = method("CExtIdleNotification", "update", "uint32_t elapsedMs")
    note.update = lambda self, elapsed=0: timed(self, elapsed)
    proto = type("Protocol", (), {
        name: method("CIdleNotifyProtocol", name, args) for name, args in
        (("onActivity", ""), ("setInhibit", "bool inhibited"), ("setTimers", "uint32_t elapsedMs"))})
    return note, proto, env


def dimmer_code(world):
    env = {"stderr": "err", "current": world.current, "brightness": world.brightness,
           "battery": lambda: not world.ac, "stay_awake": lambda: world.awake,
           "puts": world.say, "printf": lambda f, *a: world.say(f % a),
           "fprintf": lambda s, f, *a: world.say(f % a)}
    for name in ("const char *blocked", "void restore", "void dim", "void check_level"):
        body = block(function(POLICY, f"static {name}("))
        exec(f"def {name.split()[-1].strip('*')}(p):\n{body}", env)
    for name in ("idled", "resumed"):
        exec(f"def {name}(ptr, event):\n{block(function(DIM, f'static void {name}('))}", env)
    return env


# ---- the replayed machine ----


class World:
    """One run. Times are milliseconds since the last touch at zero."""

    def __init__(self, notify=NOTIFY, dimmer="installed", ac=False, react=None):
        self.now, self.queue, self.count = 0, [], 0
        self.level, self.ac, self.awake, self.lit = FULL, ac, False, True
        self.inhibitors, self.locked = 0, False
        self.log, self.marks, self.inbox = [], [], []
        self.lit_full = self.lit_dim = self.level_ms = 0
        self.wakes = self.commands = 0
        self.react, self.touching = react, False
        self.note, proto, env = compositor(notify)
        self.idle = env["PROTO"] = proto()
        self.idle.isInhibited, self.idle.m_notifications = False, []
        self.code = dimmer_code(self)
        self.app = Obj(idle=False, lost=False, policy=Obj(
            apply=True, ignore_stay_awake=False, before=0, target=0))
        self.poll_at = None
        self.kind = dimmer
        if dimmer == "watch":
            # Created first, so real input reaches it first.
            self.input_idle = False
            self.listen(DIM_AFTER, self.on_input, obey=False)
        self.dim_note = self.listen(DIM_AFTER, self.on_dim)
        if dimmer == "watch":
            self.listen(0, self.on_inhibitor)
        self.listen(LOCK_AFTER, self.on_lock)
        self.drain()

    # Compositor side
    def listen(self, timeout, handler, obey=True):
        note = self.note()
        note.m_timeoutMs, note.m_obeyInhibitors, note.m_idled = timeout, obey, False
        note.m_resource = Obj(sendIdled=lambda: self.inbox.append((handler, True)),
                              sendResumed=lambda: self.inbox.append((handler, False)))
        note.m_timer = Obj(due=None)

        def update_timeout(ms):
            note.m_timer.due = None if ms is None else self.now + ms
            if ms is not None:
                self.push(self.now + ms, "timer", note)
        note.m_timer.updateTimeout = update_timeout
        self.idle.m_notifications.append(note)
        note.update()
        return note

    def recheck(self):  # recheckIdleInhibitorStatus()
        self.idle.setInhibit(self.inhibitors > 0)

    # Panel side
    def current(self):
        return self.level

    def brightness(self, level):
        self.commands += 1
        if level < 0:
            return self.level
        self.level = level
        self.marks.append((self.now, level, self.touching))
        return 0

    def say(self, text):
        self.log.append((self.now, text.strip()))

    # Clients
    def on_dim(self, idle):
        if self.kind == "watch" and not idle:
            self.app.idle = False
            if not self.input_idle:
                self.code["resumed"](self.app, None)
            elif self.app.policy.target:
                self.app.idle = True  # a window event, not a person
            return
        if self.kind == "backoff" and not idle:
            self.back_off()
        self.code["idled" if idle else "resumed"](self.app, None)

    def back_off(self):
        """Apple's IODisplayWrangler rule: a touch within 20 s of a dim doubles
        the next wait, up to 10 minutes. Here a dim that lasts resets it."""
        dimmed = [at for at, level, _ in self.marks if level < FULL]
        quick = self.app.policy.target and self.now - dimmed[-1] < 20_000
        self.idle.m_notifications.remove(self.dim_note)
        self.dim_note.m_timer.due = None
        self.dim_note = self.listen(min(DIM_AFTER * 2, 600_000) if quick else DIM_AFTER, self.on_dim)

    def on_input(self, idle):
        self.input_idle = idle
        if not idle and self.app.policy.target:
            self.code["resumed"](self.app, None)

    def on_inhibitor(self, idle):
        if not idle and self.app.policy.target:
            self.code["resumed"](self.app, None)

    def on_lock(self, idle):
        if idle and not self.awake:
            self.locked = True
            self.push(self.now + BLANK_AFTER, "blank", None)

    def drain(self):
        """Deliver events, then run the tail of dim.c's loop once."""
        mine = False
        while self.inbox:
            handler, idle = self.inbox.pop(0)
            mine |= handler != self.on_lock
            handler(idle)
        if mine:
            self.tail()

    def tail(self):
        self.wakes += 1
        policy = self.app.policy
        if self.app.idle:
            self.code["check_level"](policy)
        elif policy.target:
            self.code["restore"](policy)
        self.poll_at = self.now + 1000 if policy.target else None
        if self.poll_at:
            self.push(self.poll_at, "poll", None)

    # Clock
    def push(self, at, kind, value):
        self.count += 1
        heapq.heappush(self.queue, (at, self.count, kind, value))

    def advance(self, at):
        ms = at - self.now
        if self.lit:
            if self.level < FULL:
                self.lit_dim += ms
            else:
                self.lit_full += ms
            self.level_ms += self.level * ms
        self.now = at

    def run(self, events, until):
        for at, kind, value in events:
            self.push(at, kind, value)
        while self.queue and self.queue[0][0] <= until:
            at, _, kind, value = heapq.heappop(self.queue)
            if kind == "timer" and value.m_timer.due != at:
                continue
            if kind == "poll" and self.poll_at != at:
                continue
            if kind == "blank" and not self.locked:
                continue
            self.advance(at)
            self.touching = kind == "input"
            before = self.app.policy.target
            if kind == "timer":
                value.m_timer.due = None
                value.onTimerFired()
            elif kind == "poll":
                self.tail()
            elif kind == "blank":
                self.lit = False
            elif kind == "input":
                self.lit, self.locked = True, False
                self.idle.onActivity()
            elif kind == "window":
                self.recheck()
            elif kind == "inhibit":
                self.inhibitors += value
                self.recheck()
            elif kind == "charger":
                self.ac = value
            elif kind == "stay-awake":
                self.awake = value
            elif kind == "force":
                self.idle.setTimers(value)
            self.drain()
            if self.react and not before and self.app.policy.target:
                self.push(self.now + self.react, "input", None)
        self.advance(until)
        return self

    def summary(self):
        dims = [m for m in self.marks if m[1] < FULL]
        lifts = [m for m in self.marks if m[1] >= FULL]
        return {"first_dim_s": dims[0][0] / 1000 if dims else None, "dims": len(dims),
                "brightened_untouched": sum(not m[2] for m in lifts),
                "lit_full_s": self.lit_full / 1000, "lit_dim_s": self.lit_dim / 1000,
                "panel_off_s": (self.now - self.lit_full - self.lit_dim) / 1000,
                "dimmer_wakes": self.wakes, "brightness_commands": self.commands}


GUARDED = patched(NOTIFY, GUARD)
VARIANTS = {"installed": {}, "watch": {"dimmer": "watch"}, "guard": {"notify": GUARDED},
            "backoff": {"dimmer": "backoff", "notify": GUARDED}}


def every(seconds, until, kind="window"):
    return [(t * 1000, kind, None) for t in range(seconds, until, seconds)]


HALF_HOUR = 1800
SCENARIOS = [
    ("Nobody there, nothing happens", {}, []),
    ("One window opens or closes at 150 s", {}, [(150_000, "window", None)]),
    ("A window event every 4 minutes", {}, every(240, HALF_HOUR)),
    ("A window event every minute", {}, every(60, HALF_HOUR)),
    ("Video starts at 120 s, ends at 300 s", {}, [(120_000, "inhibit", 1), (300_000, "inhibit", -1)]),
    ("Video 10-600 s, unplugged at 300 s", {"ac": True},
     [(10_000, "inhibit", 1), (300_000, "charger", False), (600_000, "inhibit", -1)]),
    ("Charger in at 120 s, out at 130 s", {}, [(120_000, "charger", True), (130_000, "charger", False)]),
    ("Unplugged at 100 s, already idle", {"ac": True}, [(100_000, "charger", False)]),
    ("Reader nudges 3 s after each dim", {"react": 3000}, []),
]


def main():
    rows = []
    for title, setup, events in SCENARIOS:
        for name, variant in VARIANTS.items():
            world = World(**setup, **variant).run(events, HALF_HOUR * 1000)
            rows.append({"scenario": title, "variant": name, **world.summary()})
    print(json.dumps(rows, indent=1))


if __name__ == "__main__":
    main()
