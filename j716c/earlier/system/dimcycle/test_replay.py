#!/usr/bin/env python3
"""Offline checks for the idle guard. Every run uses the translated sources."""
import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import replay
from replay import FULL, GUARDED, NOTIFY, World

END = 1_800_000
TEST = "if (isInhibited == inhibited)\n        return;\n\n    isInhibited = inhibited;"


class Checked(World):
    """Stops if the panel is ever dim while an app is asking it to stay awake."""

    def drain(self):
        super().drain()
        if self.inhibitors and self.app.policy.target:
            raise AssertionError(f"dim under an inhibitor at {self.now} ms")


def trace(rng):
    """Input, chargers, inhibitors and Stay Awake at random. Windows are separate."""
    events, windows, held = [], [], 0
    for at in sorted(rng.sample(range(1, END), rng.randint(3, 25))):
        kind = rng.choice(["input", "charger", "inhibit", "stay-awake"])
        value = rng.random() < 0.5
        if kind == "inhibit":
            value = -1 if held and value else 1
            held += value
        events.append((at, kind, value))
    for _ in range(rng.randint(1, 30)):
        windows.append((rng.randrange(1, END), "window", None))
    return events, windows


def outcome(world):
    return world.marks, world.log, world.summary(), world.level_ms


def run(source, events, cls=World, **kw):
    return cls(notify=source, **kw).run(sorted(events, key=lambda e: e[0]), END)


def same_as_no_windows(source, seeds=range(250)):
    """With the guard, window events must change nothing at all."""
    for seed in seeds:
        rng = random.Random(seed)
        events, windows = trace(rng)
        plain = outcome(run(NOTIFY, events, ac=seed % 2 == 0))
        if outcome(run(source, events + windows, Checked, ac=seed % 2 == 0)) != plain:
            return False
    return True


class Guard(unittest.TestCase):
    def test_window_events_change_nothing(self):
        self.assertTrue(same_as_no_windows(GUARDED))

    def test_installed_code_fails_that_check(self):
        self.assertFalse(same_as_no_windows(NOTIFY))

    def test_one_window_brightens_an_untouched_panel(self):
        event = [(150_000, "window", None)]
        self.assertEqual(run(NOTIFY, event).marks[1], (150_000, FULL, False))
        self.assertEqual(len(run(GUARDED, event).marks), 1)

    def test_blank_waits_305_s_after_the_last_window_event(self):
        for at in (10_000, 150_000, 299_000):
            event = [(at, "window", None)]
            self.assertEqual(run(NOTIFY, event).summary()["panel_off_s"], (END - at - 305_000) / 1000)
            self.assertEqual(run(GUARDED, event).summary()["panel_off_s"], 1495)

    def test_inhibitor_restores_at_once_and_restarts_the_wait(self):
        events = [(120_000, "inhibit", 1), (300_000, "inhibit", -1)]
        for source in (NOTIFY, GUARDED):
            world = run(source, events, Checked)
            self.assertEqual([m[:2] for m in world.marks], [(90_000, 120), (120_000, FULL), (390_000, 120)])

    def test_touch_restores_at_once(self):
        world = run(GUARDED, [(200_000, "input", None)])
        self.assertIn((200_000, FULL, True), world.marks)

    def test_forced_idle_is_the_one_difference(self):
        # forceidle marks everyone idle even under an inhibitor. Today the next
        # window event takes that back. With the guard it stays until a touch.
        events = [(1000, "inhibit", 1), (2000, "force", 90_000), (3000, "window", None)]
        self.assertEqual(run(NOTIFY, events).level, FULL)
        self.assertEqual(run(GUARDED, events).level, 120)
        self.assertEqual(run(GUARDED, events + [(4000, "input", None)]).level, FULL)

    def test_wrong_guards_are_caught(self):
        self.assertEqual(GUARDED.count(TEST), 1)
        wrong = {
            "inverted": TEST.replace("==", "!="),
            "assigned first": "isInhibited = inhibited;\n if (isInhibited == inhibited)\n return;",
            "ignores starts": TEST.replace("isInhibited == inhibited", "inhibited"),
            "ignores ends": TEST.replace("isInhibited == inhibited", "!inhibited"),
            "never stored": TEST.replace("isInhibited = inhibited;", ""),
        }
        for name, text in wrong.items():
            with self.subTest(name):
                try:
                    passed = same_as_no_windows(GUARDED.replace(TEST, text), range(60))
                except AssertionError:
                    passed = False
                self.assertFalse(passed)


class Dimmer(unittest.TestCase):
    def test_replay_follows_the_real_policy_source(self):
        charger = [(120_500, "charger", True)]  # seen by the next one-second check
        self.assertEqual(run(NOTIFY, charger).marks[1][:2], (121_000, FULL))
        real = replay.POLICY
        try:
            replay.POLICY = real.replace("} else if (now < 0 || blocked(p)) {", "} else if (now < 0) {")
            self.assertNotEqual(real, replay.POLICY)
            self.assertEqual(len(run(NOTIFY, charger).marks), 1)
        finally:
            replay.POLICY = real

    def test_watching_input_in_the_dimmer_fixes_only_the_flash(self):
        world = run(NOTIFY, [(150_000, "window", None)], dimmer="watch")
        self.assertEqual(len(world.marks), 1)
        self.assertEqual(world.summary()["panel_off_s"], 1345)

    def test_back_off_halves_repeat_dims_for_a_reader(self):
        plain = World(notify=GUARDED, react=3000).run([], END).summary()["dims"]
        apple = World(notify=GUARDED, react=3000, dimmer="backoff").run([], END).summary()["dims"]
        self.assertEqual((plain, apple), (19, 10))


if __name__ == "__main__":
    unittest.main(verbosity=2)
