# SPDX-License-Identifier: MIT
"""A policy model of the GPU die's PMGR domains (gpx, afr, gfx) on build 58, J716c.

It models code paths and the DT's own statements, not the silicon:

* PMGR word (pmgr-pwrstate.c): target, actual, AUTO_ENABLE, PS_MIN. A domain counts
  as active at probe if actual is ACTIVE, or target is ACTIVE with AUTO_ENABLE
  (apple_pmgr_ps_is_active). Probe writes apple,min-state into PS_MIN (1156-1160)
  and raises an always-on domain found inactive, with AUTO_ENABLE (1204-1219).
* A1, hardware auto-PM: with AUTO_ENABLE, target ACTIVE and no work, the word rests
  at PS_MIN (pmgr-pwrstate.c:739-742; t6050-peripherals.dtsi on macOS's floor). A
  parent rests no lower than its live children.
* A2, genpd: an always-on domain is never powered off. Otherwise it is powered off
  at late_init when unused, and in a system sleep's noirq phase once all its devices
  are suspended. A device with runtime PM disabled (the GPU: "unsupported", live)
  counts as in use at runtime.
* A3, the sleep: the commit stops the GPU firmware in its last steps, after noirq
  (t6050-j716c-sleep-full.dtsi: "On through the commit"); the GPU driver then lowers
  GFX itself and raises it on wake (g17/sleep.rs). A firmware-driven wake resets
  PS_MIN, which resume_noirq writes back (pmgr-pwrstate.c:743-750).

Invariant: GFX, AFR and GPX are targeted ACTIVE whenever the GPU firmware runs.
"""

import random
import unittest

ACTIVE, CLKGATE, PWRGATE = 0xF, 4, 0
HANDOFF = 'handoff'          # a floor the DT does not set: unknown without a root read
PARENTS = {'gfx': ('afr', 'gpx'), 'afr': (), 'gpx': ()}
ORDER = ('gpx', 'afr', 'gfx')

BUILD58 = dict(always_on={'gpx', 'afr', 'gfx'}, min_state={'afr': PWRGATE, 'gfx': PWRGATE})
DROP_GFX = dict(always_on={'gpx', 'afr'}, min_state={'afr': PWRGATE, 'gfx': PWRGATE})
DROP_ALL = dict(always_on=set(), min_state={'afr': PWRGATE, 'gfx': PWRGATE})
NO_FLOOR = dict(always_on={'gpx', 'afr', 'gfx'}, min_state={})     # before the DT floor


class Word:
    def __init__(self, target, actual, auto, ps_min):
        self.target, self.actual, self.auto, self.ps_min = target, actual, auto, ps_min


class Model:
    def __init__(self, policy, gpu_bound=True, gpu_before_late_init=True):
        self.always_on = set(policy['always_on'])
        self.min_state = dict(policy['min_state'])
        # The boot chain: GPX on; AFR and GFX lowered, PS_MIN 4, no auto-PM (the log's
        # "off at boot" needs exactly that under apple_pmgr_ps_is_active).
        self.w = {'gpx': Word(ACTIVE, ACTIVE, True, HANDOFF),
                  'afr': Word(CLKGATE, CLKGATE, False, CLKGATE),
                  'gfx': Word(CLKGATE, CLKGATE, False, CLKGATE)}
        self.genpd_on = {}
        self.attached = False
        self.fw = False
        self.busy = False
        self.gpu_bound = gpu_bound
        self.early = gpu_before_late_init
        self.violations = []
        self.raised_at_boot = []

    # ------------------------------------------------------------ helpers
    def check(self, where):
        if self.fw:
            for d in ORDER:
                if self.w[d].target != ACTIVE:
                    self.violations.append('%s: %s not on while the firmware runs' % (where, d))

    def _on(self, d, auto=True):
        for p in PARENTS[d]:
            if not self.genpd_on.get(p):
                self._on(p)
        w = self.w[d]
        w.target, w.actual, w.auto = ACTIVE, ACTIVE, auto
        self.genpd_on[d] = True

    def _off(self, d):
        w = self.w[d]
        w.target, w.actual, w.auto = PWRGATE, PWRGATE, False
        self.genpd_on[d] = False

    def _in_use(self, d, noirq=False):
        if d == 'gfx':
            return self.attached and not noirq
        return any(self.genpd_on.get(c) for c, ps in PARENTS.items() if d in ps)

    def settle(self):
        """A1: an idle, auto-managed word rests at its floor; parents no lower than children."""
        for d in ('gfx', 'afr', 'gpx'):
            w = self.w[d]
            if w.target != ACTIVE:
                continue
            if not w.auto or (d == 'gfx' and self.busy):
                w.actual = ACTIVE
                continue
            child = [self.w[c].actual for c, ps in PARENTS.items() if d in ps]
            if any(a == ACTIVE or a == HANDOFF for a in child):
                w.actual = ACTIVE
            elif w.ps_min == HANDOFF:
                w.actual = HANDOFF
            else:
                w.actual = max([w.ps_min] + [a for a in child if a != HANDOFF])

    # ------------------------------------------------------------ lifecycle
    def boot(self):
        for d in ORDER:                                   # apple_pmgr_ps probe
            w = self.w[d]
            if d in self.min_state:
                w.ps_min = self.min_state[d]
            active = w.actual == ACTIVE or (w.target == ACTIVE and w.auto)
            if d in self.always_on and not active:
                self.raised_at_boot.append(d)
                self._on(d)
            elif active:
                w.auto = True
                self.genpd_on[d] = True
            else:
                self.genpd_on[d] = False
        if self.gpu_bound and self.early:
            self.probe_gpu()
        for d in ('gfx', 'afr', 'gpx'):                    # genpd_power_off_unused
            if d not in self.always_on and self.genpd_on.get(d) and not self._in_use(d):
                self._off(d)
        if self.gpu_bound and not self.early:
            self.probe_gpu()
        self.settle()
        self.check('boot')

    def probe_gpu(self):
        self.attached = True                               # dev_pm_domain_attach powers it on
        if not self.genpd_on.get('gfx'):
            self._on('gfx')
        self.fw = True                                     # RTKit boot, firmware running
        self.check('gpu probe')

    def work(self):
        self.busy = True
        self.settle()
        self.check('work')

    def idle(self):
        self.busy = False                                  # cores off 2 ms after the last job
        self.settle()
        self.check('idle')

    def sleep(self, deep):
        self.busy = False
        for d in ('gfx', 'afr', 'gpx'):                     # genpd noirq: all devices suspended
            if d not in self.always_on and self.genpd_on.get(d) and not self._in_use(d, True):
                self._off(d)
                self.check('noirq')
        if self.fw:                                        # the commit stops the firmware
            self.fw = False
            g = self.w['gfx']                              # driver: auto off, bridge, lower
            g.auto, g.target, g.actual = False, PWRGATE, PWRGATE
        if deep:                                           # the SoC powers down
            for d in ORDER:
                self.w[d].ps_min = CLKGATE if d != 'gpx' else HANDOFF
        # wake
        if deep:                                           # apple_pmgr_ps_resume_noirq
            for d in ORDER:
                if d in self.min_state:
                    self.w[d].ps_min = self.min_state[d]
            for d in ORDER:
                if self.genpd_on.get(d) and d != 'gfx':
                    w = self.w[d]
                    w.target, w.auto = ACTIVE, True
        for d in ('gpx', 'afr'):                           # genpd resume_noirq
            if not self.genpd_on.get(d):
                self._on(d)
        if self.attached:                                  # driver up(): raise, auto on, restart
            self._on('gfx')
            self.fw = True
        self.settle()
        self.check('wake')

    def floors(self):
        return {d: self.w[d].actual for d in ORDER}


def booted(policy, **kw):
    m = Model(policy, **kw)
    m.boot()
    return m


class Build58(unittest.TestCase):
    def test_boot_raises_afr_and_gfx_as_logged(self):
        m = booted(BUILD58)
        self.assertEqual(m.raised_at_boot, ['afr', 'gfx'])
        self.assertEqual(m.violations, [])

    def test_idle_rests_power_gated(self):
        m = booted(BUILD58)
        m.work()
        self.assertEqual(m.floors(), {'gpx': ACTIVE, 'afr': ACTIVE, 'gfx': ACTIVE})
        m.idle()
        self.assertEqual(m.floors(), {'gpx': HANDOFF, 'afr': PWRGATE, 'gfx': PWRGATE})
        self.assertEqual(m.violations, [])

    def test_sleep_cycles_keep_the_floor_and_the_invariant(self):
        for deep in (False, True):
            m = booted(BUILD58)
            m.work()
            m.sleep(deep)
            m.idle()
            self.assertEqual(m.floors()['gfx'], PWRGATE, deep)
            self.assertEqual(m.floors()['afr'], PWRGATE, deep)
            self.assertEqual(m.violations, [], deep)

    def test_random_lifecycles(self):
        rnd = random.Random(58)
        for _ in range(500):
            m = booted(BUILD58, gpu_before_late_init=rnd.random() < 0.5)
            for _ in range(rnd.randrange(1, 12)):
                step = rnd.choice(('work', 'idle', 's2idle', 'deep'))
                if step in ('s2idle', 'deep'):
                    m.sleep(step == 'deep')
                else:
                    getattr(m, step)()
            m.idle()
            self.assertEqual(m.violations, [])
            self.assertEqual((m.floors()['afr'], m.floors()['gfx']), (PWRGATE, PWRGATE))


class Alternatives(unittest.TestCase):
    def test_dropping_gfx_always_on_saves_nothing_at_idle(self):
        for early in (True, False):
            a, b = booted(BUILD58, gpu_before_late_init=early), \
                booted(DROP_GFX, gpu_before_late_init=early)
            a.idle()
            b.idle()
            self.assertEqual(a.floors(), b.floors())
            self.assertEqual(b.violations, [])

    def test_dropping_gfx_always_on_breaks_the_sleep_commit(self):
        for policy in (DROP_GFX, DROP_ALL):
            for deep in (False, True):
                m = booted(policy)
                m.sleep(deep)
                self.assertTrue(any(v.startswith('noirq: gfx') for v in m.violations),
                                (policy, deep, m.violations))

    def test_without_the_dt_floor_idle_rests_clock_gated(self):
        m = booted(NO_FLOOR)
        m.idle()
        self.assertEqual((m.floors()['afr'], m.floors()['gfx']), (CLKGATE, CLKGATE))

    def test_unbound_gpu(self):
        """Even with no GPU driver, dropping always-on is not lower: genpd registers the
        domains off and never writes them, so they keep the boot chain's clock-gated
        state, while build 58's raise turns on auto-PM over the power-gated floor."""
        a, b = booted(BUILD58, gpu_bound=False), booted(DROP_ALL, gpu_bound=False)
        a.idle()
        b.idle()
        self.assertEqual((a.floors()['afr'], a.floors()['gfx']), (PWRGATE, PWRGATE))
        self.assertEqual((b.floors()['afr'], b.floors()['gfx']), (CLKGATE, CLKGATE))
        self.assertEqual(b.genpd_on['gfx'], False)


class ModelBites(unittest.TestCase):
    """The model must be able to fail."""

    def test_a_firmware_left_running_is_caught(self):
        m = booted(BUILD58)
        m.w['gfx'].target = PWRGATE
        m.check('probe')
        self.assertTrue(m.violations)

    def test_no_auto_pm_holds_active(self):
        m = booted(BUILD58)
        m.w['gfx'].auto = False
        m.idle()
        self.assertEqual(m.floors()['gfx'], ACTIVE)

    def test_busy_gpu_holds_the_parents(self):
        m = booted(BUILD58)
        m.work()
        self.assertEqual(m.floors()['afr'], ACTIVE)


if __name__ == '__main__':
    unittest.main()
