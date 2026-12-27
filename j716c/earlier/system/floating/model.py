"""Camera-safe full screen in pure Python. No Lua, compositor, build or process.

A line-by-line port of
  * Hyprland's fullscreen controller, handler, focus takeover and actions
    (summit/cutout/lab/hypr, the source of the installed commit),
  * the stand-ins and rig in summit/system/workspacereview/tests,
  * the installed and candidate cutout.lua.
It is only trusted because test_floating.py reproduces the saved C++/Lua
results with it. Then it adds what that simulator left out: Omarchy's floating
workspaces, the titlebar plugin's reserved space, idle inhibition and stacking.
"""
import heapq

TAG, CHROME, RESTORE = "eyelinux-cutout", "eyelinux-cutout-toolbar", "eyelinux-cutout-max"
TITLEBAR = 30  # TITLEBAR_HEIGHT in Omarchy's workspace-modes.lua


class Mon:
    def __init__(self, name, box, top):
        self.name, self.box, self.top, self.active = name, box, top, None


class Space:
    def __init__(self, n, mon):
        self.id, self.mon, self.area = n, mon, None
        self.tiled, self.float = {}, {}  # window -> [internal, client], one map per handler


class Win:
    def __init__(self, n, ws, floating):
        self.id, self.ws, self.mon, self.floating = n, ws, ws.mon, floating
        self.mapped, self.inactive, self.told, self.sync = True, False, False, None
        self.group, self.tags, self.configures = 0, set(), 0
        self.box, self.floatbox, self.goal, self.sent = None, (200, 200, 640, 400), (0, 0, 0, 0), None
        self.allowed, self.titled, self.game = False, True, False


class Sim:
    """sim.cpp plus the compiled controller. `titles` models the titlebar plugin."""

    def __init__(self, titles=False):
        self.e, self.h = Mon("eDP-1", (0, 0, 1728, 1117), 32), Mon("HDMI-A-1", (1728, 0, 1440, 900), 32)
        self.spaces = {1: Space(1, self.e), 2: Space(2, self.e), 5: Space(5, self.h)}
        self.e.active, self.h.active = self.spaces[1], self.spaces[5]
        self.windows, self.active, self.queued, self.maxed, self.groups = [], None, False, set(), 0
        self.titles, self.no_bar, self.rules = titles, False, {}
        self.emit = self.ipc = self.on_rules = lambda *a: None
        self.inhibited, self.rechecks, self.restarts, self.guarded, self.idle_log = False, 0, 0, 0, []
        for s in self.spaces.values():
            self.recheck(s)

    # controller queries
    @staticmethod
    def handler(w):
        return w.ws.float if w.floating else w.ws.tiled

    def modes(self, w):
        return self.handler(w).get(w) or (0, 0)

    def is_fs(self, w, mode=None):
        i = self.modes(w)[0]
        return i != 0 if mode is None else i == mode

    @staticmethod
    def first(h):  # unordered_map: a new entry goes to the front
        if h:
            for w in reversed(h):
                if h[w][0]:
                    return w
        return None

    def fs_window(self, s):
        return self.first(s.float) or self.first(s.tiled)

    def fs_mode(self, s):
        w = self.first(s.float)
        if w:
            return s.float[w][0]
        w = self.first(s.tiled)
        return s.tiled[w][0] if w else 0

    # layout
    def reserved(self, w):
        mode = self.modes(w)[0]
        if mode == 2:
            return 0, 0
        border = 0 if TAG in w.tags else 2
        # barDeco.cpp reserves its height for every floating window it is not
        # told to skip. decorate = false stops the drawing, not the space.
        bar = TITLEBAR if self.titles and w.titled and w.floating and not (self.no_bar and TAG in w.tags) else 0
        return border, bar

    def send(self, w):
        if w.goal != w.sent:
            w.sent = w.goal
            w.configures += 1

    def setpos(self, w, b):
        fs = self.is_fs(w)
        if fs:
            if not self.queued:
                return
            self.queued = False
        w.box = b
        r, t = (0, 0) if w.floating and not fs else self.reserved(w)
        w.goal = (b[0] + r, b[1] + r + t, b[2] - 2 * r, b[3] - 2 * r - t)
        self.send(w)

    def recheck(self, s):
        m = s.mon
        g = 0 if m.name == "eDP-1" and self.rules.get(s.id) and self.fs_mode(s) == 1 else 10
        x, y, w, h = m.box
        s.area = (x + g, y + m.top + g, w - 2 * g, h - m.top - 2 * g)

    def syncpos(self, h):
        w = self.first(h)
        if not w:
            return
        if h[w][0] == 2:
            if w.goal != w.mon.box:
                self.queued = True
                self.setpos(w, w.mon.box)
        else:
            a, (r, t) = w.ws.area, self.reserved(w)
            if w.goal != (a[0] + r, a[1] + r + t, a[2] - 2 * r, a[3] - 2 * r - t):
                self.queued = True
                self.setpos(w, a)

    def recalc(self, s):
        self.recheck(s)
        if self.first(s.float) or self.first(s.tiled):
            self.syncpos(s.float)
            self.syncpos(s.tiled)
            return
        t = [w for w in self.windows if w.ws is s and w.mapped and not w.floating and not w.inactive]
        if t:
            x, y, w, h = s.area
            for i, o in enumerate(t):
                self.setpos(o, (x + w / len(t) * i, y, w / len(t), h))

    def recalc_mon(self, m):
        if m.active:
            self.recalc(m.active)

    def refresh(self):
        for s in self.spaces.values():
            self.recalc(s)

    def props(self, w):
        if w.mapped:
            self.on_rules(w)

    # FullscreenHandler.cpp / FullscreenController.cpp
    @staticmethod
    def put(h, w, k, mode):
        e = h.get(w)
        if e:
            e[k] = mode
        elif mode:
            h[w] = [mode, 0] if k == 0 else [0, mode]
        for o in [o for o, v in h.items() if not v[0] and not v[1]]:
            del h[o]

    def set_client(self, w, mode):
        self.put(self.handler(w), w, 1, mode)
        w.told = mode == 2

    def set_internal(self, w, mode, aware):
        if not w.mapped:
            return
        s, now = w.ws, self.modes(w)[0]
        if not now and not aware:
            cover = self.fs_window(s)
            if cover:
                self.set_mode(cover, 0)
        if now == mode:
            self.props(w)
            self.recalc_mon(w.mon)
            self.recalc(s)
            return
        h = self.handler(w)
        if w.floating and mode and not self.is_fs(w):
            w.floatbox = w.box
        self.put(h, w, 0, mode)
        self.props(w)
        self.recalc_mon(w.mon)
        self.recalc(s)
        if mode:
            self.queued = True
            self.setpos(w, w.mon.box if mode == 2 else s.area)
        above = self.first(h) is None  # setNoMembersAboveFullscreen
        for o in self.windows:
            if o.ws is s and not h.get(o, (0,))[0]:
                o.allowed = above
        if not mode and w.floating:
            self.setpos(w, w.floatbox)
        self.recalc(s)
        self.ipc("fullscreen")
        self.emit("window.fullscreen", w)
        self.props(w)
        self.recalc_mon(w.mon)
        self.recalc(s)
        self.send(w)
        self.recalc(s)
        self.recheck_idle()

    def set_mode(self, w, internal=None, client=None, aware=False):
        sync = w.sync is not False
        ti, tc, old = internal or 0, client or 0, tuple(self.modes(w))
        if client == 2 and old[0] == 1:
            self.maxed.add(w)
        elif client == 0 and w in self.maxed:
            tc = 1
            self.maxed.discard(w)
        else:
            ti = old[0] if internal is None else internal
            tc = old[1] if client is None else client
        if aware:  # the actions ask for the layout's handler, so the old state goes first
            changed = True
            if sync:
                self.set_client(w, 0)
                self.set_internal(w, 0, False)
            else:
                if old[0]:
                    self.set_internal(w, 0, False)
                if old[1]:
                    self.set_client(w, 0)
        else:
            changed = internal not in (None, old[0]) or client not in (None, old[1])
        if sync:
            changed = changed or ti != tc
            if internal is not None and client is None:
                tc = ti
            else:
                ti = tc
        if changed:
            self.set_client(w, tc)
            self.set_internal(w, ti, aware)
        self.maxed = {o for o in self.maxed if self.modes(o)[0] == 2}

    # ConfigActions.cpp
    def act(self, w, mode):
        self.set_mode(w, 0 if self.is_fs(w, mode) else mode, None, True)

    def state(self, w, i, c):
        if tuple(self.modes(w)) == (i, c):
            return
        w.sync = False
        self.set_mode(w, i, c, True)
        m = self.modes(w)
        w.sync = m[0] == m[1]

    def mode(self, w, m, unset=False):
        if not unset or self.is_fs(w, m):
            self.act(w, m)

    def tag(self, w, t, on):
        if (t in w.tags) == on:
            return
        (w.tags.add if on else w.tags.discard)(t)
        self.props(w)
        self.recalc(w.ws)

    # InputManager's idle check. dimcycle's patch adds the early return.
    def recheck_idle(self):
        now = any(w.game and self.is_fs(w) and w.ws.mon.active is w.ws for w in self.windows)
        self.rechecks += 1
        self.guarded += now != self.inhibited
        self.inhibited = now

    # window events
    def focus(self, w):
        fs = self.fs_window(w.ws)
        if fs and fs is not w:
            if w.floating:
                w.allowed = True
            else:
                m = self.fs_mode(w.ws)
                self.set_mode(fs, 0)
                self.set_mode(w, m)
        self.active = w
        self.recheck_idle()

    def open(self, n, space=1, floating=False, full=False):
        s = self.spaces[space]
        w = Win(n, s, floating)
        self.windows.append(w)
        internal = self.fs_mode(s) if self.fs_window(s) and not full and not w.floating else None
        client = 2 if full else None
        if floating:
            self.setpos(w, w.floatbox)
        else:
            self.recalc(s)
        self.focus(w)
        if internal is not None or client is not None:
            fs = self.fs_window(s)
            if fs:
                self.set_mode(fs, 0)
            self.set_mode(w, internal, client)
        self.props(w)
        self.emit("window.open", w)  # Lua listens to openLate, at the end of mapWindow
        self.recheck_idle()
        return w

    def close(self, w):
        self.emit("window.close", w)
        if self.is_fs(w):
            self.set_mode(w, 0, 0)
        s = w.ws
        w.mapped = False
        self.windows.remove(w)
        if self.active is w:
            self.active = None
        nxt = next((o for o in self.windows if w.group and o.group == w.group), None)
        if nxt:
            nxt.inactive = False
            self.props(nxt)
        self.recalc(s)
        nxt = nxt or next((o for o in self.windows if o.ws is s and not o.inactive), None)
        if nxt:  # the closing window still counts as full screen here
            self.focus(nxt)
        s.tiled.pop(w, None)
        s.float.pop(w, None)
        self.maxed.discard(w)
        self.recheck_idle()

    def client(self, w, on):
        if on:
            self.set_mode(w, None, 2)
        elif self.modes(w)[1] == 2:
            self.set_mode(w, None, 0)

    def group(self, a, b):
        if not a.group:
            self.groups += 1
            a.group = self.groups
        b.group = a.group
        m = self.modes(a)[0]
        if m:
            self.set_mode(a, 0)
        a.inactive, b.inactive = True, False
        self.props(b)
        self.recalc(b.ws)
        if m:
            self.set_mode(b, m)
        self.active = b

    def move(self, w, space):
        s, old = self.spaces[space], w.ws
        if s is old:
            return
        m = self.modes(w)[0]
        if m:
            self.set_mode(w, 0)
        w.ws, w.mon = s, s.mon
        self.emit("window.move_to_workspace", w)
        self.props(w)
        for o in self.windows:
            if w.group and o.group == w.group:
                o.ws, o.mon = s, s.mon
        self.recalc(s)
        self.recalc(old)
        if m:
            self.set_mode(w, m)

    def set_floating(self, w, on):  # CLayoutManager::changeFloatingMode
        if w.floating == on:
            return
        m = self.modes(w)[0]
        if m:
            self.set_mode(w, 0)
        # The other handler has its own map. A client-only entry stays behind.
        w.floating = on
        if on:
            self.setpos(w, w.floatbox)
        self.recalc(w.ws)
        if m:
            self.set_mode(w, m)


class Installed:
    """summit/cutout/cutout.lua"""

    def __init__(self, rig):
        self.r, self.sim = rig, rig.sim
        self.pending, self.managed, self.maximized, self.moved, self.stale = set(), {}, set(), set(), set()
        self.sim.rules, self.paused = {}, False
        rig.later = True

    @staticmethod
    def panel(w):
        return w.mon.name == "eDP-1"

    def tag(self, w, t, on):
        self.sim.tag(w, t, bool(on))

    def edges(self, *_):
        wanted = {w.ws.id for w in self.sim.windows if TAG in w.tags and self.panel(w) and not self.paused}
        rules = self.sim.rules
        for n in wanted | set(rules):
            if rules.get(n) != (n in wanted):
                rules[n] = n in wanted
                self.r.later = True

    def state(self, w, i, c):
        self.sim.state(w, i, c)

    def release(self, w, inside, client):
        self.managed.pop(w, None)
        if inside == 2 and self.sim.modes(w)[0] == 1 and RESTORE not in w.tags:
            self.state(w, 0, client)
        for t in (TAG, CHROME, RESTORE):
            self.tag(w, t, False)
        self.state(w, inside, client)
        if inside == client:
            w.sync = None
        (self.maximized.add if inside == 1 else self.maximized.discard)(w)
        self.edges()

    def leave(self, w):
        n = 1 if RESTORE in w.tags else 0
        self.release(w, n, n)

    def reconcile(self, w):
        inside, client = self.sim.modes(w)
        ours, moved = TAG in w.tags, w in self.moved
        self.moved.discard(w)
        if not self.panel(w):
            if ours:
                if inside == 0:
                    self.release(w, 0, 0)
                else:
                    self.release(w, 2, 0 if CHROME in w.tags else 2)
            return
        if inside == 2:
            if not ours:
                self.tag(w, RESTORE, w in self.maximized)
            self.managed[w] = True
            self.tag(w, CHROME, client == 0)
            self.tag(w, TAG, True)
            self.edges()
            self.state(w, 1, client)
        elif ours:
            if inside == 0:
                self.release(w, 0, 0)
            elif moved and CHROME not in w.tags:
                self.managed[w] = True
                self.edges()
                self.state(w, 1, 2)
            elif client == 0 and CHROME not in w.tags:
                self.leave(w)
            elif client == 1:
                self.release(w, 1, 1)
            else:
                self.managed[w] = True
                self.edges()
                if client == 2:
                    self.tag(w, CHROME, False)
        else:
            (self.maximized.add if inside == 1 else self.maximized.discard)(w)

    def defer(self, w):
        if self.paused or w in self.pending:
            return
        self.pending.add(w)

        def later():
            self.pending.discard(w)
            if w.mapped and not self.paused:
                self.reconcile(w)
        self.r.timer(later, 1)

    def rescan(self, *_):
        for w in list(self.sim.windows):
            if self.sim.modes(w)[0] or TAG in w.tags:
                self.defer(w)

    on_fullscreen = on_open = defer

    def on_move(self, w):
        if TAG in w.tags:
            self.moved.add(w)
        self.defer(w)

    def on_update(self, w):
        if w in self.managed:
            i, c = self.sim.modes(w)
            if i == 1 and c != (0 if CHROME in w.tags else 2):
                self.defer(w)

    def on_close(self, w):
        was = self.managed.pop(w, None)
        self.maximized.discard(w)
        self.moved.discard(w)
        self.stale.discard(w)
        if was is not None:
            self.r.timer(self.edges, 1)

    def unset_maximized(self, w):
        """hl.dsp.window.fullscreen({mode = "maximized", action = "unset"})"""
        self.sim.mode(w, 1, True)

    def stop(self):  # eyelinux_cutout_stop
        self.paused = True
        for w in [w for w in self.sim.windows if TAG in w.tags]:
            i, c = self.sim.modes(w)
            self.release(w, 2 if i == 1 else 0, c if i == 1 else 0)
        self.edges()

    def left(self):
        return sum(map(len, (self.pending, self.managed, self.maximized, self.moved, self.stale)))


class Candidate(Installed):
    """summit/system/workspacereview/candidate/cutout.lua"""

    def keep(self, w, toolbar, client):
        self.managed[w] = client
        self.tag(w, CHROME, toolbar)
        self.tag(w, TAG, True)
        self.edges()
        self.state(w, 1, client)

    def hand_over(self, w):
        heir = None
        for o in self.sim.windows:  # as the rig reports workspace.fullscreen_window
            if o.ws is w.ws and self.sim.modes(o)[0]:
                heir = o
        if not heir or w not in self.managed or heir in self.managed or heir in self.maximized:
            return
        if self.sim.modes(heir)[0] == 1 and (w.group and heir.group == w.group or not heir.floating):
            self.tag(heir, RESTORE, False)
            self.keep(heir, False, 2)

    def reconcile(self, w):
        inside, client = self.sim.modes(w)
        ours, toolbar, moved = TAG in w.tags, CHROME in w.tags, w in self.moved
        self.moved.discard(w)
        if moved and w in self.stale and not ours and inside == 0 and client == 2:
            self.release(w, 0, 0)
        elif not self.panel(w):
            if ours:
                if inside == 0:
                    self.release(w, 0, 0)
                else:
                    self.release(w, 2, self.managed.get(w, 0 if toolbar else 2))
        elif inside == 2:
            if not ours:
                self.tag(w, RESTORE, w in self.maximized)
            self.keep(w, client != 2, 2 if client == 2 else 0)
        elif not ours:
            (self.maximized.add if inside == 1 else self.maximized.discard)(w)
        elif inside == 0 and client == 2 and self.managed.get(w) == 0:
            self.keep(w, True, 2)
        elif inside == 0:
            self.hand_over(w)
            self.release(w, 0, 0)
        elif moved:
            self.keep(w, toolbar, self.managed.get(w, 0 if toolbar else 2))
        elif client == 0 and not toolbar:
            self.leave(w)
        elif client == 1:
            self.release(w, 1, 1)
        else:
            self.managed[w] = client
            self.edges()

    def rescan(self, *_):
        self.edges()
        super().rescan()

    def on_move(self, w):
        self.moved.add(w)
        if TAG in w.tags:
            self.stale.add(w)
        self.defer(w)

    def on_update(self, w):
        want = self.managed.get(w)
        if want is not None and tuple(self.sim.modes(w)) != (1, want):
            self.defer(w)


class NoUnset:
    """Omarchy's "unset maximized" no longer applies to our windows, and the
    titlebar plugin gives up its height on them. Fits either module."""

    def __init__(self, rig):
        super().__init__(rig)
        self.sim.no_bar = True

    def unset_maximized(self, w):
        if TAG not in w.tags:  # ours is full screen, not maximized
            super().unset_maximized(w)


class InstalledFloating(NoUnset, Installed):
    """installed.patch on the installed module"""


class Patched(NoUnset, Candidate):
    """candidate/cutout.lua here: candidate.patch on the reviewed candidate."""

    def heir(self, w):
        h = None
        for o in self.sim.windows:
            if o.ws is w.ws and self.sim.modes(o)[0]:
                h = o
        return h

    def hand_over(self, w):
        h = self.heir(w)
        if not h or w not in self.managed or h in self.managed or h in self.maximized:
            return
        if self.sim.modes(h)[0] == 1 and (w.group and h.group == w.group or not h.floating):
            toolbar = CHROME in h.tags
            self.tag(h, RESTORE, False)
            self.keep(h, toolbar, 0 if toolbar else 2)

    def inherited(self, w):
        return any(o.ws is w.ws and TAG in o.tags and o in self.managed and not self.sim.modes(o)[0] for o in self.sim.windows)

    def reconcile(self, w):
        inside, client = self.sim.modes(w)
        ours, toolbar = TAG in w.tags, CHROME in w.tags
        if self.panel(w) and inside == 1 and not ours and w not in self.maximized and not w.floating and self.inherited(w):
            self.moved.discard(w)
            return
        self.record(w, inside, ours)
        lost = self.panel(w) and ours and inside == 0 and not (client == 2 and self.managed.get(w) == 0)
        back = lost and toolbar and self.heir(w) is not None
        super().reconcile(w)
        if back:  # its toolbar view returns with full screen
            self.tag(w, CHROME, True)

    def record(self, w, inside, ours):  # maximized on another display
        if not self.panel(w) and not ours and inside != 2:
            (self.maximized.add if inside == 1 else self.maximized.discard)(w)

    def stop(self):
        super().stop()
        for w in self.sim.windows:
            self.tag(w, CHROME, False)


class RestoreAfter(Candidate):
    """The rejected alternative: let Omarchy drop it, then put it back."""

    def __init__(self, rig):
        super().__init__(rig)
        self.sim.no_bar = True

    def unset_maximized(self, w):
        ours, toolbar, client = TAG in w.tags, CHROME in w.tags, self.managed.get(w)
        super().unset_maximized(w)
        if ours:
            self.r.timer(lambda: w.mapped and self.keep(w, toolbar, client), 1)


class Omarchy:
    """default/hypr/workspace-modes.lua: only what touches full screen."""

    def __init__(self, rig, spaces):
        self.r, self.sim, self.spaces, self.busy = rig, rig.sim, spaces, False

    def arrange(self, w):
        if w.mapped and w.ws.id in self.spaces and not w.floating and not self.sim.modes(w)[0]:
            self.sim.set_floating(w, True)

    def on_open(self, w):
        if w.ws.id in self.spaces:
            for o in list(self.sim.windows):
                if o is not w and o.ws is w.ws and self.sim.modes(o)[0] == 1:
                    (self.r.module.unset_maximized if self.r.module else lambda x: self.sim.mode(x, 1, True))(o)
        self.arrange(w)

    def later(self, w):
        self.r.timer(lambda: self.arrange(w), 1)


class Rig:
    """rig.lua: events, timers, the bar strip and message counting."""

    def __init__(self, module=None, floating=(), titles=False):
        self.now, self.seq, self.timers, self.later, self.wakes, self.messages = 0, 0, [], False, 0, 0
        self.strip_at, self.seen, self.space, self.delivered = None, {}, 1, {}
        self.sim, self.make = Sim(titles), module
        self.sim.emit, self.sim.ipc = self.emit, self.ipc
        self.floating = floating
        self.load()
        self.run()

    def load(self):
        self.timers, self.later, self.module = [], False, None
        self.omarchy = Omarchy(self, self.floating) if self.floating else None  # loads first
        self.sim.rules, self.sim.on_rules = {}, lambda w: None
        if self.make:
            self.module = self.make(self)
            self.sim.on_rules = self.module.on_update
            self.timer(self.module.rescan, 25)

    def timer(self, f, ms):
        self.seq += 1
        heapq.heappush(self.timers, (self.now + ms, self.seq, f))

    def emit(self, name, w=None):
        o, m = self.omarchy, self.module
        if o and name == "window.open":
            o.on_open(w)
        elif o and name in ("window.fullscreen", "window.move_to_workspace"):
            o.later(w)
        if m:
            {"window.fullscreen": m.on_fullscreen, "window.open": m.on_open, "window.close": m.on_close,
             "window.move_to_workspace": m.on_move, "workspace.active": m.edges}.get(name, m.rescan)(*([w] if w else []))

    def ipc(self, name):
        self.strip_at = self.now + 12

    def strip(self):
        for w, (mode, tagged) in self.seen.items():
            if mode == 1 and tagged and w.mapped and w.ws.id == self.space and w.mon.name == "eDP-1":
                return True
        return False

    def deliver(self):
        for w in self.sim.windows:
            v = (w.goal[2], w.goal[3], w.told)
            if self.delivered.get(w) != v:
                self.delivered[w] = v
                self.messages += 1

    def run(self, ms=60):
        stop = self.now + ms
        self.deliver()
        while True:
            if self.later:
                self.later = False
                self.sim.refresh()
                self.deliver()
            at = self.timers[0][0] if self.timers else float("inf")
            if self.strip_at is not None and self.strip_at < at and self.strip_at <= stop:
                self.now, self.strip_at = self.strip_at, None
                self.seen = {w: (self.sim.modes(w)[0], TAG in w.tags) for w in self.sim.windows}
            elif at <= stop:
                self.now, _, f = heapq.heappop(self.timers)
                self.wakes += 1
                f()
                self.deliver()
            else:
                break
        self.now = stop

    # user actions
    def super_f(self, w):
        if self.module and TAG in w.tags:
            self.module.leave(w)
        else:
            self.sim.act(w, 2)

    def toolbar(self, w):
        c = 0 if self.sim.modes(w)[1] == 2 else 2
        self.sim.state(w, 2, c)

    def go(self, n):
        self.space = n
        s = self.sim.spaces[n]
        s.mon.active = s
        self.sim.refresh()
        self.emit("workspace.active")

    def move(self, w, n):
        self.sim.move(w, n)
        self.ipc("movewindowv2")

    def bring(self, w, n):
        """Actions::moveToWorkspace, followed: move, show and focus in one go."""
        mode = self.sim.modes(w)[0]
        self.move(w, n)
        self.sim.set_mode(w, mode)
        self.go(n)
        self.sim.focus(w)

    def dock(self, n, external):
        sim, s = self.sim, self.sim.spaces[n]
        if s.mon.active is s:
            s.mon.active = None
        s.mon = sim.h if external else sim.e
        for w in sim.windows:
            if w.ws is s:
                w.mon = s.mon
        s.mon.active = s
        sim.refresh()
        self.emit("workspace.move_to_monitor")
        self.emit("monitor.layout_changed")

    def reload(self):
        self.load()
        self.later = True
        self.emit("config.reloaded")
        self.ipc("configreloaded")

    def look(self, w):
        i, c = self.sim.modes(w)
        x, y, ww, h = w.goal
        return f"{i}/{c} {x:.0f},{y:.0f} {ww:.0f}x{h:.0f} app:{'full' if w.told else 'normal'}{' strip' if self.strip() else ''}"


NAMES = ["open", "open floating", "open fullscreen", "close", "F11", "F11", "Super+F", "Alt+Tab", "Alt+Tab", "toolbar",
         "switch workspace", "move", "reload", "maximize", "group tab", "group tab", "dock"]
MORE = NAMES + ["bring", "bring"]  # and carrying a window along to the other workspace


def plan(seed, steps=40, names=NAMES):
    x, p = seed * 7919 + 17, [("open", 1), ("open", 1)]

    def r(n):
        nonlocal x
        x = (x * 1103515245 + 12345) % 2147483648
        return (x >> 12) % n + 1
    for _ in range(steps):
        what = names[r(len(names)) - 1]
        p.append((what, r(1000)))
    return p


def step(s, what, n, state):
    """One action of compare.lua. Returns the window that had focus."""
    sim = s.sim

    def here():
        return [w for w in sim.windows if w.ws.id == s.space and not w.inactive]

    def focused():
        a = sim.active
        return a if a and a.ws.id == s.space else None
    f = focused()
    if what[:4] == "open":
        if len(sim.windows) < 4:
            floats = what == "open floating" or s.space in s.floating  # Omarchy's open rule
            sim.open(state["next"], s.space, floats, what == "open fullscreen")
            state["next"] += 1
    elif what == "Alt+Tab":
        t = here()
        if t:
            sim.focus(t[n % len(t)])
    elif what == "switch workspace":
        s.go(2 if s.space == 1 else 1)
        t = here()
        if t and not focused():
            sim.focus(([w for w in t if sim.modes(w)[0]] or t[:1])[-1])
    elif what == "reload":
        s.reload()
    elif what == "dock":
        state["docked"] = not state.get("docked")
        s.dock(1, state["docked"])
    elif f and what == "close":
        sim.close(f)
    elif f and what == "F11":
        sim.client(f, not f.told)
    elif f and what == "Super+F":
        s.super_f(f)
    elif f and what == "toolbar":
        s.toolbar(f)
    elif f and what == "move":
        s.move(f, (1, 2, 5)[n % 3])
        s.run()
        t = here()
        if t and not focused():
            sim.focus(t[0])
    elif f and what == "bring":
        n = (1, 2)[n % 2]
        if n != f.ws.id:
            s.bring(f, n)
    elif f and what == "group tab":
        if not f.floating:
            for w in sim.windows:
                if w is not f and w.ws.id == s.space and not w.floating and not sim.modes(w)[0] and w.group in (0, f.group):
                    sim.group(f, w)
                    break
    elif f and what == "maximize" and not sim.modes(f)[0]:
        sim.mode(f, 1)
    s.run()
    return f


def play(module, p, floating=(), titles=False, remember=False):
    """compare.lua's play(). `remember` keeps one thing its baseline repair wipes:
    stock returns to the toolbar view after a neighbour had full screen."""
    s, state, trace, records = Rig(module, floating, titles), {"next": 1}, [], 0
    sim = s.sim
    lost, had = set(), set()
    for what, n in p:
        a = sim.active
        if a in lost and what in ("F11", "Super+F", "toolbar", "maximize"):
            lost.discard(a)
            a.sync = None
        f = step(s, what, n, state)
        if remember:
            now = {w for w in sim.windows if sim.modes(w)[0]}
            lost = {w for w in lost | (had - now) if w.mapped and w not in now and (w in lost or any(o.ws is w.ws for o in now))}
            had = now
        for w in sim.windows:
            if not module or w.mon.name != "eDP-1":
                i, c = sim.modes(w)
                if w not in lost and i == c and (i != 2 or what == "toolbar" and w is f):
                    w.sync = None
        now, want = {}, False
        cover = [(w.ws, w) for w in sim.windows if sim.modes(w)[0]]
        for w in sim.windows:
            i, c = sim.modes(w)
            mode, inside = str(i), w.mon.name == "eDP-1"
            if not module:
                if inside and i == 2:
                    mode = "full"
            elif TAG in w.tags:
                mode = "full" if inside and i == 1 and w.goal == (0, 32, 1728, 1085) else "broken"
            elif inside and i == 1 and c != 1:
                mode = "stuck"
            if mode == "full" and w.ws.id == s.space:
                want = True
            told = "app full" if w.told else "app normal"
            records += w.told != (c == 2)
            if mode == "0" and not w.inactive and not any(a is w.ws and o is not w for a, o in cover):
                told += " at %.0f,%.0f %.0fx%.0f" % w.goal
            if w.inactive:
                told += " tab"
            now[w.id] = mode + "/" + told + (" floating" if w.floating else "")
        trace.append((now, s.strip() if module else want, want, records))
    for w in list(sim.windows):
        sim.close(w)
    s.run(100)
    wakes = s.wakes
    s.run(3600 * 1000)
    return trace, s.module.left() if module else 0, s.wakes - wakes


def compare(p, a, b):
    """compare.lua's rules: (kind, step, window) of the first difference, or None."""
    for k, (what, _) in enumerate(p):
        x, y = a[k][0], b[k][0]
        if x == y:
            continue
        diff = [(i, v, y.get(i) or "") for i, v in x.items() if y.get(i) != v]
        for i, v, got in diff:
            if k and got.startswith("1/app normal") and v.startswith("0/app normal") and b[k - 1][0].get(i, "").startswith("full"):
                return "restore", k, i
            if what == "close" and v.startswith("1/app normal") and got.startswith("0/app normal"):
                return "close", k, i
            if what in ("move", "dock") and v.replace("app normal", "app full") == got:
                return "move", k, i
            if v.startswith("0/app full") and got.startswith("0/app normal"):
                return "stale", k, i
        return "bad", k, diff[0][0]
    return None


def lines(windows):
    return "  ".join(f"{i}:{windows[i]}" for i in sorted(windows))
