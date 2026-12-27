#!/usr/bin/python3 -IB
"""Lifecycle and failure model of the AUSS backport (patches/0001) on build 58.

A model, not the kernel. It transcribes from build 58:
  * the PMGR probe (drivers/pmdomain/apple/pmgr-pwrstate.c): a domain with
    apple,always-on that the boot loader left off is turned on and never
    powered off; a firmware-owned one is never touched; any other keeps the
    boot loader's state, and genpd powers it off at late init if unused; a
    child found on at probe powers its parents first
    (apple_pmgr_ps_hold_parents());
  * genpd: a domain is on while a device or child needs it, parents on before
    children, children off before parents;
  * the sleep entry's AUSS step, its refusal and its wake
    (drivers/soc/apple/sleep-t6050.h: the snapshot, t6050_auss_lower(),
    t6050_auss_restore(), the replay "parent first");
and the J716c tree: FAB5_SOC (firmware-owned), AUSS, and per router n = 0..2
CIOn and CIO_AUSSn, whose parents are CIOn and AUSS (ADT and DT agree).

Physical rule checked on every hardware write: a word is never on while a
parent word is off. Sleep rule (build 58's own comment): a sleep committed
with AUSS on resets the machine.

  nice -n 19 python3 -I -B tests/test_auss_model.py [-v]
"""
import random, unittest

ROUTERS = (0, 1, 2)
WORDS = ['FAB5', 'AUSS'] + ['CIO%d' % n for n in ROUTERS] + ['CIO_AUSS%d' % n for n in ROUTERS]
# hardware truth (ADT): the parents a word needs on
PHYS = dict({'FAB5': [], 'AUSS': ['FAB5']},
            **{'CIO%d' % n: [] for n in ROUTERS},
            **{'CIO_AUSS%d' % n: ['CIO%d' % n, 'AUSS'] for n in ROUTERS})
# t6050_auss_words: children first, AUSS last
AUSS_WORDS = ['CIO_AUSS%d' % n for n in ROUTERS] + ['AUSS']


class Reset(Exception):
    """The machine reset: a sleep committed with AUSS on."""


class Violation(AssertionError):
    pass


class HW:
    def __init__(self, loader_on):
        self.on = {w: w in loader_on for w in WORDS}
        self.on['FAB5'] = True
        self.writes = []
        self.fail_on, self.stuck_on = set(), set()

    def set(self, w, v):
        """One power-word write; False if the word did not get there."""
        self.writes.append((w, v))
        if v and (w in self.fail_on or not all(self.on[p] for p in PHYS[w])):
            return False                 # a word cannot come up under an off parent
        if not v and w in self.stuck_on:
            return False
        if not v:
            for c, ps in PHYS.items():
                if w in ps and self.on[c]:
                    raise Violation('%s off under %s, which is on' % (w, c))
        self.on[w] = v
        return True


class Kernel:
    """Build 58 with the baseline DT ('base') or the backport ('auss')."""

    def __init__(self, dt, hw, declared=None, lower_auss=True, restore_parent_first=True):
        self.dt, self.hw = dt, hw
        self.lower_auss, self.restore_parent_first = lower_auss, restore_parent_first
        self.parents = declared or dict(
            {'FAB5': [], 'AUSS': ['FAB5'] if dt == 'auss' else []},
            **{'CIO%d' % n: [] for n in ROUTERS},
            **{'CIO_AUSS%d' % n: ['CIO%d' % n, 'AUSS'] for n in ROUTERS})
        self.always_on = {'FAB5'} | ({'AUSS'} if dt == 'base' else set())
        self.gen = {}                 # genpd's view
        self.devices = set()          # routers holding their domains
        self.log = []
        for w in WORDS:               # probe, in DT order (parents first)
            self._probe(w)
        self.late_init()

    # ---- probe and genpd
    def _probe(self, w):
        if w == 'FAB5':
            self.gen[w] = True        # firmware-owned: on, never written
            return
        active = self.hw.on[w]
        if w in self.always_on and not active:
            self.log.append('always-on domain %s is off at boot, turning it on' % w)
            active = self.hw.set(w, True)
        if active and len(self.parents[w]) >= 2:   # apple_pmgr_ps_hold_parents()
            for p in self.parents[w]:
                self._on(p)
        self.gen[w] = active

    def _needed(self, w):
        if w in self.always_on:
            return True
        if any(w in ('CIO%d' % r, 'CIO_AUSS%d' % r) for r in self.devices):
            return True
        return any(self.gen[c] and w in ps for c, ps in self.parents.items())

    def _on(self, w):
        if self.gen[w]:
            return True
        for p in self.parents[w]:
            if not self._on(p):
                return False
        if not self.hw.set(w, True):
            self._settle()           # genpd unwinds the parents it raised
            return False
        self.gen[w] = True
        return True

    def _settle(self):
        """Power off every unneeded domain, children before parents."""
        changed = True
        while changed:
            changed = False
            for w in reversed(WORDS):
                if self.gen[w] and not self._needed(w):
                    if self.hw.set(w, False):
                        self.gen[w] = False
                        changed = True

    def late_init(self):
        self._settle()               # genpd_power_off_unused()

    def attach(self, r):
        """Router r powers its domains (CIO first, CIO_AUSS later)."""
        self.devices.add(r)
        if not (self._on('CIO%d' % r) and self._on('CIO_AUSS%d' % r)):
            self.devices.discard(r)
            self._settle()
            return False
        return True

    def detach(self, r):
        self.devices.discard(r)
        self._settle()

    # ---- sleep (sleep-t6050.h)
    def sleep(self, refuse=False):
        snap = dict(self.hw.on)       # the snapshot comes first
        lowered, saved, timeouts = [], {}, 0
        for w in AUSS_WORDS:          # t6050_auss_lower()
            if w == 'AUSS' and not self.lower_auss:
                continue
            saved[w] = self.hw.on[w]
            if not self.hw.on[w]:
                continue
            ok = self.hw.set(w, False)
            lowered.append(w)
            timeouts += not ok
        if refuse:                    # t6050_auss_restore(): AUSS first
            order = list(reversed(lowered)) if self.restore_parent_first else lowered
            for w in order:
                self.hw.set(w, saved[w])
            return dict(lowered=lowered, timeouts=timeouts, slept=False)
        if self.hw.on['AUSS']:
            raise Reset('sleep committed with AUSS on')
        for w in WORDS:               # replay, parents first
            if snap[w] and not self.hw.on[w]:
                self.hw.set(w, True)
        return dict(lowered=lowered, timeouts=timeouts, slept=True)

    # ---- checks
    def check(self):
        for w in WORDS:
            if self.hw.on[w]:
                for p in PHYS[w]:
                    if not self.hw.on[p]:
                        raise Violation('%s on with parent %s off' % (w, p))
            if self.gen[w] != self.hw.on[w]:
                raise Violation('genpd thinks %s is %s' % (w, self.gen[w]))
        for r in self.devices:
            if not (self.hw.on['CIO_AUSS%d' % r] and self.hw.on['AUSS']):
                raise Violation('router %d active without CIO_AUSS and AUSS' % r)


LOADER = {'FAB5'}            # this boot's loader state: AUSS and its children off


class Lifecycle(unittest.TestCase):

    def test_boot(self):
        b = Kernel('base', HW(LOADER))
        a = Kernel('auss', HW(LOADER))
        self.assertEqual(b.log, ['always-on domain AUSS is off at boot, turning it on'])
        self.assertEqual(b.hw.writes, [('AUSS', True)])
        self.assertEqual((a.log, a.hw.writes), ([], []))   # the backport writes nothing
        self.assertTrue(b.hw.on['AUSS'])
        self.assertFalse(a.hw.on['AUSS'])
        b.check()
        a.check()

    def test_router_attach_detach(self):
        for dt in ('base', 'auss'):
            k = Kernel(dt, HW(LOADER))
            for r in ROUTERS:
                self.assertTrue(k.attach(r))
                k.check()
            k.detach(0)
            k.detach(1)
            k.check()
            self.assertTrue(k.hw.on['AUSS'])           # router 2 still holds it
            k.detach(2)
            k.check()
            self.assertEqual(k.hw.on['AUSS'], dt == 'base')
            self.assertFalse(any(k.hw.on['CIO_AUSS%d' % n] for n in ROUTERS))

    def test_idle_sleep(self):
        b, a = Kernel('base', HW(LOADER)), Kernel('auss', HW(LOADER))
        rb, ra = b.sleep(), a.sleep()
        self.assertEqual(rb['lowered'], ['AUSS'])      # baseline: the entry takes it down
        self.assertEqual(ra['lowered'], [])            # backport: already off, nothing to do
        self.assertTrue(b.hw.on['AUSS'])               # the replay raised it again
        self.assertFalse(a.hw.on['AUSS'])
        b.check()
        a.check()

    def test_sleep_with_a_router(self):
        for dt in ('base', 'auss'):
            k = Kernel(dt, HW(LOADER))
            k.attach(1)
            res = k.sleep()
            self.assertEqual(res['lowered'], ['CIO_AUSS1', 'AUSS'])
            k.check()
            self.assertTrue(k.hw.on['CIO_AUSS1'] and k.hw.on['AUSS'])

    def test_refused_sleep_restores(self):
        for dt in ('base', 'auss'):
            for routers in ((), (0,), (0, 2)):
                k = Kernel(dt, HW(LOADER))
                for r in routers:
                    k.attach(r)
                before = dict(k.hw.on)
                k.sleep(refuse=True)
                self.assertEqual(k.hw.on, before)
                k.check()


class Failures(unittest.TestCase):

    def test_auss_fails_to_come_on(self):
        """A router attach with AUSS failing: the attach fails cleanly."""
        hw = HW(LOADER)
        k = Kernel('auss', hw)
        hw.fail_on.add('AUSS')
        self.assertFalse(k.attach(0))
        k.check()
        self.assertFalse(any(hw.on[w] for w in ('AUSS', 'CIO0', 'CIO_AUSS0')))
        hw.fail_on.clear()
        self.assertTrue(k.attach(0))                   # and works when AUSS does
        k.check()

    def test_auss_stuck_on_at_entry(self):
        """AUSS refuses to go off at the entry: build 58 only counts the
        timeout and goes on, so the commit resets the machine. With the
        backport an idle machine never meets this: AUSS is already off."""
        hw = HW(LOADER)
        b = Kernel('base', hw)
        hw.stuck_on.add('AUSS')
        with self.assertRaises(Reset):
            b.sleep()
        hw = HW(LOADER)
        a = Kernel('auss', hw)
        hw.stuck_on.add('AUSS')
        self.assertTrue(a.sleep()['slept'])

    def test_loader_leaves_auss_on(self):
        """If a boot loader ever leaves AUSS on, the backport lets genpd power it
        off at late init (no consumer), as for any domain without the flag."""
        k = Kernel('auss', HW(LOADER | {'AUSS'}))
        self.assertFalse(k.hw.on['AUSS'])
        self.assertEqual(k.hw.writes, [('AUSS', False)])
        k.check()

    def test_child_on_at_probe(self):
        """A CIO_AUSS word found on at probe raises its parents first, so the
        backport cannot leave a child under an off AUSS."""
        hw = HW(LOADER | {'CIO0', 'CIO_AUSS0'})        # even with AUSS reading off
        k = Kernel('auss', hw)
        self.assertEqual(hw.writes[0], ('AUSS', True))  # raised before the child's link
        k.check()
        self.assertFalse(k.hw.on['AUSS'])              # unused, so off after late init

    def test_random_lifecycles(self):
        rng = random.Random(58)
        for dt in ('base', 'auss'):
            for _ in range(300):
                hw = HW(LOADER)
                k = Kernel(dt, hw)
                for _ in range(40):
                    ev = rng.random()
                    r = rng.choice(ROUTERS)
                    if ev < 0.35:
                        k.attach(r)
                    elif ev < 0.7:
                        k.detach(r)
                    elif ev < 0.85:
                        k.sleep(refuse=rng.random() < 0.3)
                    else:
                        hw.fail_on = {'AUSS'} if rng.random() < 0.5 else set()
                        k.attach(r)
                        hw.fail_on = set()
                    k.check()
                    if dt == 'auss' and not k.devices:
                        self.assertFalse(hw.on['AUSS'])  # off whenever no router is up


class ModelBites(unittest.TestCase):
    """The checks catch the faults that would make the backport unsound."""

    def test_undescribed_dependency(self):
        """If CIO_AUSS did not name AUSS as a parent (an undescribed user),
        the backport would power a child under an off AUSS."""
        declared = dict({'FAB5': [], 'AUSS': ['FAB5']},
                        **{'CIO%d' % n: [] for n in ROUTERS},
                        **{'CIO_AUSS%d' % n: ['CIO%d' % n] for n in ROUTERS})
        k = Kernel('auss', HW(LOADER), declared=declared)
        self.assertFalse(k.attach(0))                  # the word cannot come up
        with self.assertRaises(Violation):
            k.devices.add(0)
            k.check()

    def test_entry_without_auss(self):
        k = Kernel('base', HW(LOADER), lower_auss=False)
        with self.assertRaises(Reset):
            k.sleep()

    def test_restore_children_first(self):
        k = Kernel('auss', HW(LOADER), restore_parent_first=False)
        k.attach(0)
        with self.assertRaises(Violation):
            k.sleep(refuse=True)
            k.check()


if __name__ == '__main__':
    unittest.main()
