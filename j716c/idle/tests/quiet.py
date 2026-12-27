#!/usr/bin/env python3
"""Offline: the quiet check must reject a steady one-core hog, input, and agent work, and accept a quiet desk."""
import importlib.util, sys
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("ab", __file__.rsplit("/", 2)[0] + "/ab.py")
ab = importlib.util.module_from_spec(spec); spec.loader.exec_module(ab)
class Fake:
    def __init__(self, **k): self.k = k; self.n = 0
    def second(self, until):
        self.n += 1
        return dict(dict(W=8.2 + .05 * (self.n % 3), busy=60, agent=20, hid=0), **self.k)
clock = [0.0]
ab.time = type("T", (), {"monotonic": staticmethod(lambda: clock.__setitem__(0, clock[0] + 1) or clock[0])})
bad = 0
for name, want, k in (("quiet desk", True, {}), ("steady one-core hog", False, dict(busy=1060)), ("agents working", False, dict(agent=130)), ("someone typing", False, dict(hid=9))):
    got = ab.quiet(Fake(**k))[0]; bad += got != want
    print("ok   " if got == want else "FAIL ", name, "->", "quiet" if got else "not quiet")
sys.exit(bool(bad))
