"""Named situations. `scenes.py --expect DIR` writes what fixture/floating.lua should print."""
import pathlib
import sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import model as m

FULL, TOOLBAR = "1/2 0,32 1728x1085 app:full strip", "1/0 0,32 1728x1085 app:normal strip"


def scenes(module, floats=(), titles=True):
    """Yields (group, label, wanted, got). `floats` = (1,) turns the floating workspace on."""
    def new(floating=()):
        return m.Rig(module, floating, titles)
    out = []

    def want(group, label, s, w, text):
        s.run()
        out.append((group, label, text, s.look(w)))

    g = "floating workspace"
    s = new((1,)); a = s.sim.open(1, 1, True); s.run(); s.sim.client(a, True)
    want(g, "F11", s, a, FULL)
    b = s.sim.open(2, 1, True); s.run()
    want(g, "another window opens", s, a, FULL)
    out.append((g, "and is on top", True, b.allowed and s.sim.active is b))
    want(g, "at its own size", s, b, "0/0 200,200 640x400 app:normal strip")
    s.sim.close(b); s.run(); s.sim.client(a, False)
    want(g, "leave", s, a, "0/0 200,200 640x400 app:normal")
    s = new((1,)); a = s.sim.open(1, 1, True); s.run(); s.super_f(a); s.run(); s.toolbar(a); s.run(); s.sim.open(2, 1, True)
    want(g, "toolbar view, another window opens", s, a, TOOLBAR)
    s = new((1,)); a = s.sim.open(1, 1, True); s.run(); s.sim.mode(a, 1); s.run(); s.sim.open(2, 1, True)
    want(g, "a maximized window still makes room", s, a, "0/0 200,200 640x400 app:normal")

    g = "titlebar"
    s = new(); a = s.sim.open(1, 1, True); s.run(); s.sim.client(a, True)
    want(g, "floating window, F11", s, a, FULL)
    s.sim.client(a, False); s.run(); s.sim.mode(a, 1)
    want(g, "maximized keeps its titlebar", s, a, "1/1 12,74 1704x1031 app:normal")

    g = "game"
    s = new((1,)); a = s.sim.open(1, 1, True); a.game = True; s.run(); s.sim.client(a, True); s.run()
    out.append((g, "keeps the screen awake", True, s.sim.inhibited))
    s.sim.open(2, 1, True); s.run()
    out.append((g, "still does when a window opens", True, s.sim.inhibited))

    g = "toolbar view"
    s = new(); a, b = s.sim.open(1), s.sim.open(2); s.run(); s.sim.focus(a); s.super_f(a); s.run(); s.toolbar(a); s.run(); s.sim.focus(b)
    want(g, "Alt+Tab away", s, b, FULL)
    s.sim.focus(a)
    want(g, "and back", s, a, TOOLBAR)
    s.sim.focus(b); s.run(); s.reload(); s.run(); s.sim.focus(a)
    want(g, "back after a reload", s, a, TOOLBAR)
    s.sim.client(a, True)
    want(g, "video", s, a, FULL)
    s.sim.focus(b); s.run(); s.sim.focus(a)
    want(g, "Alt+Tab during a video and back", s, a, TOOLBAR)
    s.super_f(a); s.run(); s.super_f(a)
    want(g, "Super+F twice forgets it", s, a, FULL)
    s = new(); a, b = s.sim.open(1), s.sim.open(2); s.run(); s.sim.focus(a); s.sim.group(b, a); s.super_f(a); s.run(); s.toolbar(a); s.run()
    s.sim.group(a, b); s.run(); s.sim.group(b, a)
    want(g, "group tab and back", s, a, TOOLBAR)

    s.module.stop(); s.run()
    want(g, "undo gives stock full screen back", s, a, "2/0 0,0 1728x1117 app:normal")
    out.append((g, "undo leaves no tags", 0, sum(len(w.tags) for w in s.sim.windows)))
    s = new(); a, b = s.sim.open(1), s.sim.open(2); s.run(); s.sim.focus(a); s.super_f(a); s.run(); s.toolbar(a); s.run(); s.sim.focus(b); s.run()
    s.module.stop(); s.run()
    out.append((g, "undo while a neighbour is full screen, no tags stay", 0, sum(len(w.tags) for w in s.sim.windows)))
    s = new(); a = s.sim.open(1); s.run(); s.super_f(a); s.run(); s.toolbar(a); s.run(); s.sim.mode(a, 1); s.run()
    out.append((g, "left with the maximize key, no tags stay", "0 0", f"{s.sim.modes(a)[0]} {len(a.tags)}"))

    g = "carry a window along"
    s = new(); a = s.sim.open(1); s.run(); s.sim.client(a, True); s.run(); b = s.sim.open(2, 2); s.go(2); s.sim.focus(b); s.run(); s.bring(b, 1)
    want(g, "onto a full-screen one", s, b, FULL)
    s.sim.client(b, False)
    want(g, "leave", s, b, "0/0 866,44 850x1061 app:normal")
    s = new(); a = s.sim.open(1); s.run(); s.sim.client(a, True); s.run(); b = s.sim.open(2, 2); s.go(2); s.sim.focus(b); s.sim.mode(b, 1); s.run(); s.bring(b, 1)
    want(g, "a maximized one stays maximized", s, b, "1/1 12,44 1704x1061 app:normal")
    s = new(); a = s.sim.open(1); s.run(); s.sim.client(a, True); s.run(); b = s.sim.open(2, 5); s.sim.mode(b, 1); s.run(); s.move(b, 1)
    want(g, "maximized on the external display, moved here", s, b, "1/1 12,44 1704x1061 app:normal")
    return out


def text(module):
    return "".join(f"{g}, {label}: {str(got).lower() if isinstance(got, bool) else got}\n" for g, label, _, got in scenes(module))


if __name__ == "__main__":
    if sys.argv[1:2] == ["--expect"]:
        for name, module in (("installed", m.Installed), ("installed-patched", m.InstalledFloating), ("candidate", m.Candidate), ("candidate-patched", m.Patched)):
            pathlib.Path(sys.argv[2], name + ".txt").write_text(text(module))
        sys.exit()
    for name in ("Installed", "InstalledFloating", "Candidate", "RestoreAfter", "Patched"):
        r = scenes(getattr(m, name))
        print(f"== {name}: {sum(x[2] == x[3] for x in r)} of {len(r)}")
        for group, label, want, got in r:
            if want != got:
                print(f"FAIL {group}, {label}\n     want {want}\n     got  {got}")
