// SPDX-License-Identifier: GPL-2.0-only
/*
 * lastwait: the last awake CPU waits a moment before it sleeps
 *
 * When every CPU of an M5 Max rests, the whole chip dozes: a small read that would take 52 us takes 78 us,
 * because the drive finds memory and the paths to it asleep. One CPU that stays awake, any CPU, avoids most of it.
 * So the last CPU to go idle first waits up to max_us for the next interrupt, but only if the last few sleeps were
 * so short that waiting would have paid (as KVM's halt polling does for guests).
 *
 * Where: the cpu_idle tracepoint. It is called just before the idle state is entered, with interrupts masked, RCU
 * watching, the polling flag already cleared (so every remote wake-up sends an interrupt) and before cpuidle starts
 * its clock. A masked interrupt still shows in ISR_EL1 (bit I or F), which ends the wait; the WFI that follows then
 * returns at once and the interrupt is handled as usual. The suspend path does not pass here.
 *
 * No wait instruction is used: WFI and WFIT lose registers on these cores, and WFE does not notice a masked interrupt.
 *
 * Bounds: max_us by the clock, MAX_SPINS by count, one waiting CPU at a time (the one that went idle last, because the
 * next wake-up is most likely for it), and for_s seconds until it switches itself off. A time account limits the energy:
 * every wait is paid from it, a useless one four times over, and it refills slowly. So a burst of work gets all the waiting
 * it can use, while steady light work and an idle desktop cannot spend more than refill_ms per second.
 * No locks, no allocation, no printing in the idle path.
 *
 * Parameters. All can be changed while it runs:
 *   max_us    longest wait, 0 = off at once (default 0: loading alone changes nothing)
 *   scope     0 = last awake CPU of the machine, 1 = last awake CPU of each group
 *   near_us   a sleep shorter than this would have been worth waiting for
 *   need      so many short sleeps in a row before the first wait
 *   after_us  how much longer to wait once another CPU has woken: our own wake-up is probably next
 *   bank_ms   size of the time account
 *   refill_ms what it gets back per second (1000 = no limit)
 *   dry       1 = only count, never wait
 *   for_s     switch off by itself this many seconds after max_us was last set, 0 = never
 *   stats     read only
 */
#include <linux/cpu.h>
#include <linux/cpumask.h>
#include <linux/hrtimer.h>
#include <linux/irq_work.h>
#include <linux/module.h>
#include <linux/percpu.h>
#include <linux/sched.h>
#include <linux/smp.h>
#include <linux/suspend.h>
#include <linux/topology.h>
#include <linux/tracepoint.h>
#include <asm/arch_timer.h>
#include <asm/sysreg.h>
#include <trace/events/power.h>

#define MAX_GROUPS	8
#define MACHINE		MAX_GROUPS	/* index of the machine-wide scope */
#define LIMIT_US	100		/* max_us can never exceed this */
#define MAX_SPINS	8000		/* second bound, should the clock ever stop; about 1 ms */
#define CONF_MAX	4

struct scope {
	/* written on the way into and out of idle */
	u64 slept_at;			/* when a CPU of this scope last went idle */
	unsigned int holder;		/* the waiting CPU + 1, or 0 */
	int woken;			/* another CPU woke while the holder waited */
	/* what the last sleeps looked like; racy on purpose, a lost update costs one wait */
	unsigned int conf;		/* short sleeps in a row */
	unsigned int typical;		/* length of the longer ones among them, in clock ticks */
	u64 bank, bank_at;		/* the time account, and when it was last refilled */
	u64 cpus;			/* fixed after init */
} ____cacheline_aligned;

enum { WAITS, OWN, OTHER, USELESS, BROKE, SPUN_OUT, NR_COUNTS };
static const char *const count_name[NR_COUNTS] = { "waits", "own", "other", "useless", "account_empty", "spun_out" };
#define NR_BINS 10
static const unsigned int bin_us[NR_BINS - 1] = { 10, 20, 40, 70, 100, 200, 500, 1000, 5000 };

struct counts {
	u64 n[NR_COUNTS];
	u64 waited, useless;		/* clock ticks */
	u64 sleeps[NR_BINS];		/* how long the scope slept, whole sleeps only */
};

static DEFINE_PER_CPU(struct counts, counts);
static DEFINE_PER_CPU(u8, group_of);
static struct scope scopes[MAX_GROUPS + 1];
static atomic64_t idle_cpus ____cacheline_aligned;	/* resting CPUs; the holder does not count as one */
static u64 per_us __ro_after_init;
static u64 off_at;			/* clock value at which it switches itself off, U64_MAX = never */
static bool suspended;

static unsigned int max_us, scope, near_us = 100, need = 2, after_us = 8, bank_ms = 1000, refill_ms = 15, for_s, dry;

static __always_inline u64 clock_now(void)
{
	return arch_timer_read_cntvct_el0();
}

static __always_inline struct scope *scope_of(unsigned int cpu)
{
	return &scopes[READ_ONCE(scope) ? __this_cpu_read(group_of) : MACHINE];
}

static __always_inline u64 mates(struct scope *s)
{
	return s->cpus & READ_ONCE(cpumask_bits(cpu_online_mask)[0]);
}

/* A sleep of the whole scope ended after @len ticks, or would have, had nobody waited. */
static __always_inline void learn(struct scope *s, struct counts *c, u64 len)
{
	unsigned int b = 0, conf = READ_ONCE(s->conf), typical = READ_ONCE(s->typical);
	u64 us = len;

	do_div(us, (u32)per_us);
	while (b < NR_BINS - 1 && us >= bin_us[b])
		b++;
	c->sleeps[b]++;
	if (us < READ_ONCE(near_us)) {
		if (conf < CONF_MAX)
			WRITE_ONCE(s->conf, conf + 1);
		/* Follow the longer ones: a read is one long sleep and one or two tiny ones between its interrupts. */
		WRITE_ONCE(s->typical, len >= typical ? len : typical - (typical - (u32)len) / 8);
	} else if (conf) {
		WRITE_ONCE(s->conf, 0);
	}
}

/* How long may the last CPU wait now? 0 = not at all. */
static __always_inline u64 allowed(struct scope *s, struct counts *c, u64 now, unsigned int max)
{
	u64 bank, len, full = (u64)READ_ONCE(bank_ms) * 1000 * per_us;

	if (READ_ONCE(s->conf) < READ_ONCE(need))
		return 0;
	bank = READ_ONCE(s->bank) + (now - READ_ONCE(s->bank_at)) * READ_ONCE(refill_ms) / 1000;
	bank = min(bank, full);
	WRITE_ONCE(s->bank, bank);
	WRITE_ONCE(s->bank_at, now);
	/* A quarter longer than usual, plus a little. A chain of very short sleeps so ends with a very short useless wait. */
	len = (u64)READ_ONCE(s->typical) * 5 / 4 + 5 * per_us;
	len = min(len, max * per_us);
	if (bank < 4 * len) {		/* enough for a useless one, so the account is never overdrawn */
		c->n[BROKE]++;
		return 0;
	}
	return len;
}

static __always_inline void hold(struct scope *s, struct counts *c, unsigned int me, u64 start, u64 limit)
{
	bool woken = false;
	unsigned int n;
	u64 t = start, cost;
	int why = SPUN_OUT;

	for (n = 0; n < MAX_SPINS; n++) {
		/* Any pending interrupt, or a wake-up without one (only possible while the kernel polls instead of sleeping). */
		if (read_sysreg(isr_el1) || tif_need_resched()) {
			why = OWN;
			break;
		}
		t = clock_now();
		if (t - start >= limit || READ_ONCE(s->holder) != me || !READ_ONCE(max_us)) {
			why = woken || READ_ONCE(s->woken) ? OTHER : USELESS;
			break;
		}
		if (!woken && READ_ONCE(s->woken)) {
			woken = true;
			limit = min(limit, t - start + READ_ONCE(after_us) * per_us);
		}
		isb();
		isb();
		isb();
		isb();
	}
	cost = t - start;
	c->n[WAITS]++;
	c->n[why]++;
	c->waited += cost;
	if (why == OWN) {
		if (!woken && !READ_ONCE(s->woken))
			learn(s, c, cost);
		/* The idle state is entered and left at once. That is no sleep to learn from. */
		WRITE_ONCE(s->slept_at, 0);
	} else if (why != OTHER) {
		c->useless += cost;
		cost *= 4;
		WRITE_ONCE(s->conf, 0);
	}
	WRITE_ONCE(s->bank, READ_ONCE(s->bank) - min(cost, READ_ONCE(s->bank)));
}

static __always_inline void going_idle(unsigned int cpu, unsigned int max)
{
	struct scope *s = scope_of(cpu);
	struct counts *c = this_cpu_ptr(&counts);
	u64 me = BIT_ULL(cpu), all = mates(s), now = clock_now(), resting, limit;
	unsigned int holder;

	WRITE_ONCE(s->slept_at, now);
	/* Fully ordered: of two CPUs going idle together at least one sees the other. */
	resting = atomic64_fetch_or(me, &idle_cpus) | me;
	holder = READ_ONCE(s->holder);
	if (holder)		/* only waiting; if nobody else is up, we take over from it */
		resting |= BIT_ULL(holder - 1);
	if ((resting & all) != all)
		return;
	limit = allowed(s, c, now, max);
	if (!limit || READ_ONCE(dry))
		return;
	WRITE_ONCE(s->woken, 0);
	atomic64_andnot(me, &idle_cpus);
	xchg(&s->holder, cpu + 1);
	hold(s, c, cpu + 1, now, limit);
	cmpxchg(&s->holder, cpu + 1, 0);
	atomic64_or(me, &idle_cpus);
}

static __always_inline void woke_up(unsigned int cpu)
{
	struct scope *s = scope_of(cpu);
	u64 me = BIT_ULL(cpu), all = mates(s), was = atomic64_fetch_andnot(me, &idle_cpus), since = READ_ONCE(s->slept_at);
	bool first = false;

	if (!(was & me))		/* it went idle before we looked */
		return;
	if ((was & all) == all) {
		first = true;
	} else if (READ_ONCE(s->holder) && !READ_ONCE(s->woken)) {
		WRITE_ONCE(s->woken, 1);
		first = true;
	}
	if (first && since)
		learn(s, this_cpu_ptr(&counts), clock_now() - since);
}

static void notrace lastwait_probe(void *data, unsigned int state, unsigned int cpu)
{
	unsigned int max = READ_ONCE(max_us);

	/* Off means off: one load. */
	if (!max || READ_ONCE(suspended))
		return;
	smp_rmb();	/* pairs with the releases in set_max() and pm_event() */
	if (WARN_ON_ONCE(!irqs_disabled()) || cpu != smp_processor_id())
		return;
	if (state == (unsigned int)PWR_EVENT_EXIT) {
		woke_up(cpu);
	} else {
		if (clock_now() >= READ_ONCE(off_at)) {
			WRITE_ONCE(max_us, 0);
			return;
		}
		going_idle(cpu, min(max, LIMIT_US));
	}
}

/*
 * Forget everything learnt, while switched off. A CPU that is idle now counts as awake until it next goes idle, so
 * nothing waits too early.
 */
static void forget(void)
{
	int i;

	synchronize_rcu();	/* the probe runs with interrupts masked: none that saw it switched on is still running */
	atomic64_set(&idle_cpus, 0);
	for (i = 0; i <= MAX_GROUPS; i++) {
		WRITE_ONCE(scopes[i].conf, 0);
		WRITE_ONCE(scopes[i].typical, 0);
		WRITE_ONCE(scopes[i].woken, 0);
		WRITE_ONCE(scopes[i].slept_at, 0);
		WRITE_ONCE(scopes[i].bank, (u64)bank_ms * 1000 * per_us);
		WRITE_ONCE(scopes[i].bank_at, clock_now());
	}
}

static int set_bounded(const char *val, const struct kernel_param *kp, unsigned int max)
{
	unsigned int v;
	int ret = kstrtouint(val, 0, &v);

	if (ret)
		return ret;
	if (v > max)
		return -EINVAL;
	WRITE_ONCE(*(unsigned int *)kp->arg, v);
	return 0;
}

static int set_max(const char *val, const struct kernel_param *kp)
{
	unsigned int v;
	int ret = kstrtouint(val, 0, &v);

	if (ret)
		return ret;
	if (v > LIMIT_US)
		return -EINVAL;
	if (v && per_us) {
		WRITE_ONCE(max_us, 0);
		forget();
		WRITE_ONCE(off_at, for_s ? clock_now() + (u64)for_s * USEC_PER_SEC * per_us : U64_MAX);
	}
	/* Everything above is visible before the probe sees it switched on. */
	smp_store_release(&max_us, v);
	return 0;
}

static int set_flag(const char *val, const struct kernel_param *kp) { return set_bounded(val, kp, 1); }
static int set_near(const char *val, const struct kernel_param *kp) { return set_bounded(val, kp, 1000); }
static int set_need(const char *val, const struct kernel_param *kp) { return set_bounded(val, kp, CONF_MAX); }
static int set_after(const char *val, const struct kernel_param *kp) { return set_bounded(val, kp, LIMIT_US); }
static int set_bank(const char *val, const struct kernel_param *kp) { return set_bounded(val, kp, 10000); }
static int set_refill(const char *val, const struct kernel_param *kp) { return set_bounded(val, kp, 1000); }
static int set_for(const char *val, const struct kernel_param *kp) { return set_bounded(val, kp, 86400); }

static int get_stats(char *buf, const struct kernel_param *kp)
{
	struct counts sum = {};
	int cpu, i, len = 0;

	for_each_possible_cpu(cpu) {
		const struct counts *c = per_cpu_ptr(&counts, cpu);

		for (i = 0; i < NR_COUNTS; i++)
			sum.n[i] += READ_ONCE(c->n[i]);
		for (i = 0; i < NR_BINS; i++)
			sum.sleeps[i] += READ_ONCE(c->sleeps[i]);
		sum.waited += READ_ONCE(c->waited);
		sum.useless += READ_ONCE(c->useless);
	}
	for (i = 0; i < NR_COUNTS; i++)
		len += sysfs_emit_at(buf, len, "%s %llu\n", count_name[i], sum.n[i]);
	len += sysfs_emit_at(buf, len, "waited_us %llu\nuseless_us %llu\n", div64_u64(sum.waited, per_us ?: 1), div64_u64(sum.useless, per_us ?: 1));
	for (i = 0; i < NR_BINS; i++)
		len += sysfs_emit_at(buf, len, "sleeps_%s%u %llu\n", i < NR_BINS - 1 ? "under_" : "from_", bin_us[min(i, NR_BINS - 2)], sum.sleeps[i]);
	return len;
}

#define OPS(name, setter) static const struct kernel_param_ops name = { .set = setter, .get = param_get_uint }
OPS(max_ops, set_max);
OPS(flag_ops, set_flag);
OPS(near_ops, set_near);
OPS(need_ops, set_need);
OPS(after_ops, set_after);
OPS(bank_ops, set_bank);
OPS(refill_ops, set_refill);
OPS(for_ops, set_for);
static const struct kernel_param_ops stats_ops = { .get = get_stats };
module_param_cb(max_us, &max_ops, &max_us, 0644);
module_param_cb(scope, &flag_ops, &scope, 0644);
module_param_cb(dry, &flag_ops, &dry, 0644);
module_param_cb(near_us, &near_ops, &near_us, 0644);
module_param_cb(need, &need_ops, &need, 0644);
module_param_cb(after_us, &after_ops, &after_us, 0644);
module_param_cb(bank_ms, &bank_ops, &bank_ms, 0644);
module_param_cb(refill_ms, &refill_ops, &refill_ms, 0644);
module_param_cb(for_s, &for_ops, &for_s, 0644);
module_param_cb(stats, &stats_ops, NULL, 0444);

/*
 * The one hardware fact everything rests on: does a masked interrupt show in ISR_EL1? Tried on every CPU before the
 * probe is attached, with an interrupt a CPU sends to itself and with a timer. If either stays invisible for 1 ms, five times
 * in a row, the module does not load. Interrupts are never off for longer than 1 ms.
 */
struct check {
	struct hrtimer timer;
	struct irq_work work;
	u64 ipi, tmr;
};

static void check_work(struct irq_work *w) { }
static enum hrtimer_restart check_timer(struct hrtimer *t) { return HRTIMER_NORESTART; }

static u64 until_pending(void)
{
	u64 start = clock_now(), t = start;
	unsigned int n;

	for (n = 0; n < 1000000 && t - start < 1000 * per_us; n++) {
		if (read_sysreg(isr_el1))
			return t - start + 1;
		t = clock_now();
	}
	return 0;
}

static int check_cpu(void *arg)
{
	struct check *k = arg;
	unsigned long flags;
	int tries;

	k->ipi = k->tmr = 0;
	for (tries = 0; tries < 5 && !k->ipi; tries++) {
		local_irq_save(flags);
		irq_work_queue(&k->work);
		k->ipi = until_pending();
		local_irq_restore(flags);
		irq_work_sync(&k->work);
	}
	for (tries = 0; tries < 5 && !k->tmr; tries++) {
		local_irq_save(flags);
		hrtimer_start(&k->timer, ns_to_ktime(20 * NSEC_PER_USEC), HRTIMER_MODE_REL_PINNED_HARD);
		k->tmr = until_pending();
		local_irq_restore(flags);
		hrtimer_cancel(&k->timer);
	}
	return k->ipi && k->tmr ? 0 : -ENXIO;
}

static int check_all(void)
{
	struct check *k = kzalloc(sizeof(*k), GFP_KERNEL);
	u64 ipi = 0, tmr = 0;
	unsigned int cpu;
	int ret = 0;

	if (!k)
		return -ENOMEM;
	hrtimer_setup(&k->timer, check_timer, CLOCK_MONOTONIC, HRTIMER_MODE_REL_PINNED_HARD);
	k->work = IRQ_WORK_INIT_HARD(check_work);
	for_each_online_cpu(cpu) {
		ret = smp_call_on_cpu(cpu, check_cpu, k, false);
		if (ret) {
			pr_err("CPU %u: a masked interrupt is not visible (self %llu, timer %llu ticks), not loading\n", cpu, k->ipi, k->tmr);
			break;
		}
		ipi = max(ipi, k->ipi);
		tmr = max(tmr, k->tmr);
	}
	if (!ret)
		pr_info("masked interrupts are visible on every CPU: self after at most %llu ns, 20 us timer after at most %llu ns\n",
			div64_u64(ipi * 1000, per_us), div64_u64(tmr * 1000, per_us));
	kfree(k);
	return ret;
}

static int pm_event(struct notifier_block *nb, unsigned long event, void *data)
{
	switch (event) {
	case PM_SUSPEND_PREPARE:
	case PM_HIBERNATION_PREPARE:
	case PM_RESTORE_PREPARE:
		WRITE_ONCE(suspended, true);
		break;
	case PM_POST_SUSPEND:
	case PM_POST_HIBERNATION:
	case PM_POST_RESTORE:
		forget();
		smp_store_release(&suspended, false);
		break;
	}
	return NOTIFY_DONE;
}
static struct notifier_block pm_nb = { .notifier_call = pm_event };

static int find_groups(void)
{
	unsigned int cpu, n = 0, i;

	for_each_online_cpu(cpu) {
		u64 g = cpumask_bits(topology_cluster_cpumask(cpu))[0];

		for (i = 0; i < n && scopes[i].cpus != g; i++)
			;
		if (i == n) {
			if (n == MAX_GROUPS)
				return -EINVAL;
			scopes[n++].cpus = g;
		}
		per_cpu(group_of, cpu) = i;
		scopes[MACHINE].cpus |= BIT_ULL(cpu);
	}
	return n;
}

static int __init lastwait_init(void)
{
	unsigned int start = max_us;
	int groups, ret;

	max_us = 0;
	per_us = arch_timer_get_cntfrq() / USEC_PER_SEC;
	if (!per_us || nr_cpu_ids > 64)
		return -ENODEV;

	cpus_read_lock();
	/* The groups are read from the CPUs that are up, so all must be. */
	groups = cpumask_equal(cpu_online_mask, cpu_present_mask) ? find_groups() : -EAGAIN;
	ret = groups < 0 ? groups : check_all();
	cpus_read_unlock();
	if (ret)
		return ret;

	ret = register_pm_notifier(&pm_nb);
	if (ret)
		return ret;
	ret = register_trace_cpu_idle(lastwait_probe, NULL);
	if (ret) {
		unregister_pm_notifier(&pm_nb);
		return ret;
	}
	forget();
	WRITE_ONCE(off_at, for_s ? clock_now() + (u64)for_s * USEC_PER_SEC * per_us : U64_MAX);
	smp_store_release(&max_us, start);
	pr_info("%u CPUs in %d groups, %s\n", num_online_cpus(), groups, start ? "on" : "off until max_us is set");
	return 0;
}

static void __exit lastwait_exit(void)
{
	WRITE_ONCE(max_us, 0);			/* a waiting CPU sees this within a few hundred ns */
	unregister_trace_cpu_idle(lastwait_probe, NULL);
	tracepoint_synchronize_unregister();	/* no CPU is inside the probe from here on */
	unregister_pm_notifier(&pm_nb);
}

module_init(lastwait_init);
module_exit(lastwait_exit);
MODULE_DESCRIPTION("The last awake CPU waits briefly before it sleeps");
MODULE_LICENSE("GPL");
