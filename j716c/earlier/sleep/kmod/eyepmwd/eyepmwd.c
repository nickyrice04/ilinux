// SPDX-License-Identifier: GPL-2.0-only
/*
 * eyepmwd: device power-management watchdog and reset-surviving flight
 * recorder for supervised suspend tests (summit/sleep, J716c).
 *
 * The kernel's DPM watchdog (CONFIG_DPM_WATCHDOG) is not built into the J716c
 * kernels and only covers the suspend and resume phases. This module attaches
 * to the existing device_pm_callback_start/end and power:suspend_resume
 * tracepoints, so it sees every system-sleep callback (prepare through
 * complete, at every level: PM domain, type, class, bus and driver) without
 * patching the kernel. It
 *
 *  - keeps the callbacks in flight in a table that per-CPU timers check
 *    while a PM transition runs (so one CPU stuck with interrupts masked
 *    cannot silence the check). A callback running longer than warn_ms is
 *    reported with device, driver, phase and the stack of the task running it
 *    (sleeping task: its saved stack; running task: an IPI to its CPU). After
 *    fatal_ms, or when a suspend makes no progress at all for fatal_ms, every
 *    in-flight callback and every blocked task is reported and, only if
 *    panic_on_fatal is set, the kernel panics so ramoops keeps the log and a
 *    positive kernel.panic restarts the machine;
 *  - optionally logs every callback and phase into a reserve_mem region
 *    ("region=" names it) mapped write-combined, the way ramoops maps its
 *    buffers, so entries reach DRAM without relying on cache write-back. One
 *    128-byte checksummed entry per callback is written at its start and
 *    rewritten in place when it returns. On the next boot the module reports
 *    what it found in the region (valid record, zero-filled, or garbage: the
 *    retention test), the last phase and the callbacks that never returned,
 *    and exposes the raw region as debugfs eyepmwd/previous for
 *    tools/pmrec.py.
 *
 * Apart from panic_on_fatal nothing here changes PM behaviour.
 */
#define pr_fmt(fmt) KBUILD_MODNAME ": " fmt

#include <linux/build_bug.h>
#include <linux/debugfs.h>
#include <linux/delay.h>
#include <linux/device.h>
#include <linux/hrtimer.h>
#include <linux/ktime.h>
#include <linux/minmax.h>
#include <linux/mm.h>
#include <linux/module.h>
#include <linux/panic.h>
#include <linux/percpu.h>
#include <linux/pm.h>
#include <linux/sched.h>
#include <linux/sched/debug.h>
#include <linux/sched/signal.h>
#include <linux/sched/task.h>
#include <linux/seq_file.h>
#include <linux/slab.h>
#include <linux/smp.h>
#include <linux/spinlock.h>
#include <linux/string.h>
#include <linux/suspend.h>
#include <linux/timekeeping.h>
#include <linux/tracepoint.h>
#include <linux/uaccess.h>
#include <linux/utsname.h>
#include <linux/vmalloc.h>
#include <linux/workqueue.h>

/* ---- parameters ------------------------------------------------------ */

static unsigned int warn_ms = 10000;
module_param(warn_ms, uint, 0644);
MODULE_PARM_DESC(warn_ms, "report a callback (or a suspend without progress) after this many ms, 0 = never");

static unsigned int fatal_ms;
module_param(fatal_ms, uint, 0644);
MODULE_PARM_DESC(fatal_ms, "full report after this many ms, 0 = never");

static unsigned int stall_ms = 25000;
module_param(stall_ms, uint, 0644);
MODULE_PARM_DESC(stall_ms, "report a suspend without any PM event for this many ms (longer than the pm_test delay and the freezer timeout), 0 = never");

static bool panic_on_fatal;
module_param(panic_on_fatal, bool, 0644);
MODULE_PARM_DESC(panic_on_fatal, "panic after the fatal report (pstore keeps the log; kernel.panic>0 restarts)");

static unsigned int poll_ms = 250;
module_param(poll_ms, uint, 0444);
MODULE_PARM_DESC(poll_ms, "check interval while a PM transition runs (50-5000)");

static unsigned int max_blocked = 48;
module_param(max_blocked, uint, 0644);
MODULE_PARM_DESC(max_blocked, "at most this many blocked tasks in a report");

static char *region = "";
module_param(region, charp, 0444);
MODULE_PARM_DESC(region, "reserve_mem label of the flight recorder, empty = no recorder");

static bool record = true;
module_param(record, bool, 0444);
MODULE_PARM_DESC(record, "write the recorder; 0 only reads and exposes the previous record");

static unsigned int slow_ms = 20;
module_param(slow_ms, uint, 0644);
MODULE_PARM_DESC(slow_ms, "list callbacks slower than this in the end-of-transition summary");

/* ---- recorder format (keep in sync with tools/pmrec.py) ----------------- */

#define EYEPM_MAGIC	0x4d505945	/* "EYPM" little endian */
#define EYEPM_VERSION	1
#define EYEPM_HDR_SIZE	256
#define EYEPM_ENT_SIZE	128

enum eyepm_kind { EK_CB = 1, EK_PHASE = 2, EK_NOTE = 3 };
enum eyepm_state {
	ES_START = 1,	/* callback or phase began */
	ES_DONE = 2,	/* callback or phase ended; dur_us and err valid */
	ES_END = 3,	/* callback end without a recorded start */
	ES_WARN = 4,
	ES_FATAL = 5,
	ES_ARM = 6,	/* PM transition began */
	ES_DISARM = 7,	/* PM transition ended */
	ES_LOAD = 8,	/* module loaded */
	ES_USER = 9,	/* note written through debugfs */
	ES_PANIC = 10,
	ES_STALL = 11,	/* no progress although nothing is in flight */
};
#define EF_WARNED	0x01
#define EF_FATAL	0x02
#define EF_RUNNING	0x04	/* task was on a CPU when reported */

struct eyepm_ent {
	u64 seq;		/* 1-based sequence number, 0 = empty */
	u64 t_ns;		/* start, CLOCK_MONOTONIC (stops in suspend) */
	u32 dur_us;		/* duration once done, saturating */
	u32 pid;
	u16 cpu;
	u16 event;		/* PM event (callbacks), value (phases, notes) */
	s16 err;
	u8 kind;
	u8 state;
	u8 phase;		/* index into phase_names */
	u8 flags;
	u16 rsvd[2];
	u16 csum;		/* Fletcher-16 over the entry with csum = 0 */
	char dev[40];
	char drv[24];
	char info[24];
} __packed;

enum eyepm_hstate { EH_IDLE, EH_ARMED, EH_WARNED, EH_FATAL, EH_PANIC };

struct eyepm_hdr {
	u32 magic;
	u16 version;
	u16 hdr_size;
	u32 ent_size;
	u32 nr_ents;
	u64 region_size;
	u64 phys;
	u64 boot_real_s;	/* wall clock at boot, seconds */
	u64 seq;		/* last sequence number written */
	u64 updated_ns;		/* CLOCK_MONOTONIC of the last write */
	u32 state;		/* enum eyepm_hstate */
	u32 transitions;
	u32 warnings;
	u32 flags;
	u64 rsvd;
	char release[64];
	char note[112];
} __packed;

static_assert(sizeof(struct eyepm_ent) == EYEPM_ENT_SIZE);
static_assert(sizeof(struct eyepm_hdr) == EYEPM_HDR_SIZE);

static const char *const phase_names[] = {
	"none", "dpm_prepare", "dpm_suspend", "dpm_suspend_late",
	"dpm_suspend_noirq", "dpm_resume_noirq", "dpm_resume_early",
	"dpm_resume", "dpm_complete",
};

/* ---- state ------------------------------------------------------------- */

#define EYEPM_SLOTS	64
#define EYEPM_TOP	8

struct eyepm_slot {
	struct device *dev;		/* NULL = free */
	struct task_struct *task;
	u64 start_ns;
	bool warned;
	bool fatal;
	struct eyepm_ent ent;
};

struct eyepm_stat {
	u32 dur_us;
	s16 err;
	u8 phase;
	char dev[40];
	char drv[24];
	char info[24];
};

static DEFINE_RAW_SPINLOCK(eyepm_lock);
static struct eyepm_slot slots[EYEPM_SLOTS];
static unsigned int nr_inflight, slot_overflow;
static bool armed, arm_is_suspend, in_sleep, stall_warned, stall_fatal;
static u8 cur_phase;
static u64 armed_ns, last_event_ns, phase_ns;
static u32 transitions, nr_callbacks, nr_errors, nr_warned;
static struct eyepm_stat top[EYEPM_TOP];

static struct {
	void *base;			/* write-combined mapping */
	struct eyepm_hdr *hdr;
	struct eyepm_ent *ents;		/* NULL = not recording */
	u32 nr;
	u64 seq;
	phys_addr_t phys;
	size_t size;
	void *prev;
	struct debugfs_blob_wrapper prev_blob;
} rec;

static struct tracepoint *tp_start, *tp_end, *tp_phase;
/*
 * Checks run from per-CPU pinned hrtimers, each queueing its own CPU's work
 * item, while a transition is armed. One CPU spinning with interrupts or
 * preemption disabled cannot stop the others from reporting it; a single
 * thread, an unpinned timer or one shared work item can end up waiting on
 * exactly that CPU (the bench's spin_irqsoff case showed a 40 s delay).
 */
static DEFINE_PER_CPU(struct hrtimer, eyepm_hrt);
static DEFINE_PER_CPU(struct work_struct, eyepm_work);
static struct work_struct arm_work;
static atomic_t checking = ATOMIC_INIT(0);
static struct dentry *dbg_dir;
static DEFINE_PER_CPU(call_single_data_t, eyepm_csd);
static bool csd_pinned;

/* ---- helpers --------------------------------------------------------------- */

static u16 fletcher16(const void *buf, size_t len)
{
	const u8 *p = buf;
	u32 a = 0, b = 0;

	while (len--) {
		a = (a + *p++) % 255;
		b = (b + a) % 255;
	}
	return (b << 8) | a;
}

static u8 phase_index(const char *action)
{
	u8 i;

	for (i = 1; i < ARRAY_SIZE(phase_names); i++)
		if (!strcmp(action, phase_names[i]))
			return i;
	return 0;
}

static const char *pm_verb(int event)
{
	switch (event & 0xff) {
	case PM_EVENT_SUSPEND:	return "suspend";
	case PM_EVENT_RESUME:	return "resume";
	case PM_EVENT_FREEZE:	return "freeze";
	case PM_EVENT_QUIESCE:	return "quiesce";
	case PM_EVENT_HIBERNATE: return "hibernate";
	case PM_EVENT_THAW:	return "thaw";
	case PM_EVENT_RESTORE:	return "restore";
	case PM_EVENT_RECOVER:	return "recover";
	default:		return "event";
	}
}

static void ent_fill(struct eyepm_ent *e, u8 kind, u8 state, u64 now)
{
	memset(e, 0, sizeof(*e));
	e->kind = kind;
	e->state = state;
	e->t_ns = now;
	e->cpu = raw_smp_processor_id();
	e->pid = current->pid;
	e->phase = cur_phase;
}

/* Write @e to the ring; assigns a sequence number unless it has one. */
static void rec_put_locked(struct eyepm_ent *e)
{
	struct eyepm_ent *dst;

	if (!rec.ents)
		return;
	if (!e->seq)
		e->seq = ++rec.seq;
	else if (rec.seq - e->seq >= rec.nr)
		return;		/* overwritten by newer entries */
	dst = &rec.ents[(e->seq - 1) % rec.nr];
	e->csum = 0;
	e->csum = fletcher16(e, sizeof(*e));
	memcpy(dst, e, sizeof(*e));
	rec.hdr->seq = rec.seq;
	rec.hdr->updated_ns = ktime_get_mono_fast_ns();
	wmb();		/* drain the write-combining buffers */
}

static void rec_hdr_locked(u32 state, const char *note)
{
	if (!rec.ents)
		return;
	rec.hdr->state = state;
	rec.hdr->transitions = transitions;
	rec.hdr->warnings = nr_warned;
	if (note)
		strscpy(rec.hdr->note, note, sizeof(rec.hdr->note));
	wmb();
}

static void note_locked(u8 state, int val, const char *what, const char *dev,
			const char *drv)
{
	struct eyepm_ent e;

	ent_fill(&e, EK_NOTE, state, ktime_get_mono_fast_ns());
	e.event = val;
	strscpy(e.info, what ?: "", sizeof(e.info));
	strscpy(e.dev, dev ?: "", sizeof(e.dev));
	strscpy(e.drv, drv ?: "", sizeof(e.drv));
	rec_put_locked(&e);
}

static void stat_add_locked(const struct eyepm_ent *e)
{
	int i, j;

	for (i = 0; i < EYEPM_TOP; i++)
		if (e->dur_us > top[i].dur_us)
			break;
	if (i == EYEPM_TOP)
		return;
	for (j = EYEPM_TOP - 1; j > i; j--)
		top[j] = top[j - 1];
	top[i].dur_us = e->dur_us;
	top[i].err = e->err;
	top[i].phase = e->phase;
	memcpy(top[i].dev, e->dev, sizeof(top[i].dev));
	memcpy(top[i].drv, e->drv, sizeof(top[i].drv));
	memcpy(top[i].info, e->info, sizeof(top[i].info));
}

/* ---- arming --------------------------------------------------------------- */

static void arm_locked(u64 now, bool suspend, const char *why)
{
	armed = true;
	arm_is_suspend = suspend;
	in_sleep = false;
	stall_warned = false;
	stall_fatal = false;
	armed_ns = now;
	last_event_ns = now;
	phase_ns = now;
	cur_phase = 0;
	nr_callbacks = 0;
	nr_errors = 0;
	memset(top, 0, sizeof(top));
	transitions++;
	note_locked(ES_ARM, transitions, why, NULL, NULL);
	rec_hdr_locked(EH_ARMED, why);
}

static void eyepm_tick_start(void *unused)
{
	hrtimer_start(this_cpu_ptr(&eyepm_hrt), ms_to_ktime(poll_ms),
		      HRTIMER_MODE_REL_PINNED_HARD);
}

/* Process context: start the check timer on every online CPU. */
static void eyepm_start_ticks(void)
{
	on_each_cpu(eyepm_tick_start, NULL, 1);
}

static void eyepm_arm_work(struct work_struct *w)
{
	if (READ_ONCE(armed))
		eyepm_start_ticks();
}

static void eyepm_arm(bool suspend, const char *why)
{
	unsigned long flags;

	raw_spin_lock_irqsave(&eyepm_lock, flags);
	arm_locked(ktime_get_mono_fast_ns(), suspend, why);
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);
	eyepm_start_ticks();
}

static void eyepm_disarm(const char *why)
{
	struct eyepm_stat t[EYEPM_TOP];
	unsigned long flags;
	u32 cbs, errs, left;
	u64 ms;
	int i;

	raw_spin_lock_irqsave(&eyepm_lock, flags);
	if (!armed) {
		raw_spin_unlock_irqrestore(&eyepm_lock, flags);
		return;
	}
	armed = false;
	ms = div_u64(ktime_get_mono_fast_ns() - armed_ns, NSEC_PER_MSEC);
	cbs = nr_callbacks;
	errs = nr_errors;
	left = nr_inflight;
	memcpy(t, top, sizeof(t));
	note_locked(ES_DISARM, transitions, why, NULL, NULL);
	rec_hdr_locked(EH_IDLE, NULL);
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);

	pr_info("transition %u (%s) over after %llu ms: %u callbacks, %u errors, %u still in flight\n",
		transitions, why, ms, cbs, errs, left);
	for (i = 0; i < EYEPM_TOP && t[i].dur_us; i++) {
		if (t[i].dur_us < slow_ms * USEC_PER_MSEC)
			break;
		pr_info("  slow: %s %s %s %s%u us%s\n", t[i].drv, t[i].dev,
			phase_names[t[i].phase], t[i].info, t[i].dur_us,
			t[i].err ? " (error)" : "");
	}
}

static int eyepm_pm_first(struct notifier_block *nb, unsigned long action, void *d)
{
	switch (action) {
	case PM_SUSPEND_PREPARE:
		eyepm_arm(true, "suspend_prepare");
		break;
	case PM_HIBERNATION_PREPARE:
		eyepm_arm(false, "hibernation_prepare");
		break;
	case PM_RESTORE_PREPARE:
		eyepm_arm(false, "restore_prepare");
		break;
	}
	return NOTIFY_DONE;
}

static int eyepm_pm_last(struct notifier_block *nb, unsigned long action, void *d)
{
	switch (action) {
	case PM_POST_SUSPEND:
		eyepm_disarm("post_suspend");
		break;
	case PM_POST_HIBERNATION:
		eyepm_disarm("post_hibernation");
		break;
	case PM_POST_RESTORE:
		eyepm_disarm("post_restore");
		break;
	}
	return NOTIFY_DONE;
}

/* Arm before other PREPARE notifiers run, disarm after the POST ones. */
static struct notifier_block pm_first_nb = {
	.notifier_call = eyepm_pm_first,
	.priority = INT_MAX,
};
static struct notifier_block pm_last_nb = {
	.notifier_call = eyepm_pm_last,
	.priority = INT_MIN,
};

/* ---- tracepoint probes (preemption disabled, must not sleep) -------------- */

static void probe_cb_start(void *data, struct device *dev, const char *pm_ops,
			   int event)
{
	struct eyepm_slot *s = NULL;
	struct eyepm_ent e;
	unsigned long flags;
	u64 now = ktime_get_mono_fast_ns();
	bool wake = false;
	int i;

	ent_fill(&e, EK_CB, ES_START, now);
	e.event = event;
	strscpy(e.dev, dev_name(dev) ?: "?", sizeof(e.dev));
	strscpy(e.drv, dev_driver_string(dev), sizeof(e.drv));
	strscpy(e.info, pm_ops ?: "", sizeof(e.info));

	raw_spin_lock_irqsave(&eyepm_lock, flags);
	if (!armed) {
		/* loaded mid-transition or a PM path without notifiers */
		arm_locked(now, true, "first_callback");
		wake = true;
	}
	e.phase = cur_phase;
	last_event_ns = now;
	for (i = 0; i < EYEPM_SLOTS; i++) {
		if (!slots[i].dev) {
			s = &slots[i];
			break;
		}
	}
	rec_put_locked(&e);
	if (s) {
		s->dev = dev;
		s->task = current;
		s->start_ns = now;
		s->warned = false;
		s->fatal = false;
		s->ent = e;
		nr_inflight++;
	} else {
		slot_overflow++;
	}
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);
	if (wake)
		queue_work(system_highpri_wq, &arm_work);
}

static void probe_cb_end(void *data, struct device *dev, int error)
{
	struct eyepm_slot *s = NULL;
	struct eyepm_ent late = {};
	unsigned long flags;
	u64 now = ktime_get_mono_fast_ns();
	u64 dur;
	int i;

	raw_spin_lock_irqsave(&eyepm_lock, flags);
	last_event_ns = now;
	nr_callbacks++;
	if (error)
		nr_errors++;
	for (i = 0; i < EYEPM_SLOTS; i++) {
		if (slots[i].dev == dev) {
			s = &slots[i];
			if (s->task == current)
				break;
		}
	}
	if (s) {
		dur = div_u64(now - s->start_ns, NSEC_PER_USEC);
		s->ent.dur_us = min_t(u64, dur, U32_MAX);
		s->ent.err = clamp_t(int, error, S16_MIN, S16_MAX);
		s->ent.state = ES_DONE;
		rec_put_locked(&s->ent);
		stat_add_locked(&s->ent);
		if (s->warned)
			late = s->ent;
		s->dev = NULL;
		s->task = NULL;
		nr_inflight--;
	} else {
		struct eyepm_ent e;

		ent_fill(&e, EK_CB, ES_END, now);
		e.err = clamp_t(int, error, S16_MIN, S16_MAX);
		strscpy(e.dev, dev_name(dev) ?: "?", sizeof(e.dev));
		strscpy(e.drv, dev_driver_string(dev), sizeof(e.drv));
		rec_put_locked(&e);
	}
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);

	if (late.seq)
		pr_warn("%s %s %s %s%s returned %d after %u ms\n", late.drv,
			late.dev, phase_names[late.phase], late.info,
			pm_verb(late.event), late.err, late.dur_us / 1000);
}

static void probe_phase(void *data, const char *action, int val, bool start)
{
	struct eyepm_ent e;
	unsigned long flags;
	u64 now = ktime_get_mono_fast_ns();
	u8 idx = phase_index(action);

	raw_spin_lock_irqsave(&eyepm_lock, flags);
	last_event_ns = now;
	if (idx) {
		cur_phase = start ? idx : 0;
		phase_ns = now;
		stall_warned = false;
	}
	if (!strcmp(action, "machine_suspend"))
		in_sleep = start;
	ent_fill(&e, EK_PHASE, start ? ES_START : ES_DONE, now);
	e.phase = idx ?: cur_phase;
	e.event = val;
	strscpy(e.info, action, sizeof(e.info));
	rec_put_locked(&e);
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);
}

/* ---- reports ----------------------------------------------------------- */

static void eyepm_remote_dump(void *info)
{
	pid_t pid = (pid_t)(unsigned long)info;

	if (current->pid == pid) {
		pr_warn("cpu%d is running pid %d (%s):\n", smp_processor_id(),
			pid, current->comm);
		dump_stack();
	} else {
		pr_warn("cpu%d now runs %s/%d, not pid %d\n", smp_processor_id(),
			current->comm, current->pid, pid);
	}
}

static bool csd_busy(int cpu)
{
	call_single_data_t *csd = per_cpu_ptr(&eyepm_csd, cpu);

	return READ_ONCE(csd->node.u_flags) & CSD_FLAG_LOCK;
}

/* Stack of a task that is on a CPU right now: ask that CPU for it. */
static void eyepm_dump_running(struct task_struct *t)
{
	int cpu = task_cpu(t);
	call_single_data_t *csd = per_cpu_ptr(&eyepm_csd, cpu);
	int i;

	if (csd_busy(cpu)) {
		pr_warn("cpu%d has not answered an earlier stack request: interrupts probably masked\n",
			cpu);
		return;
	}
	INIT_CSD(csd, eyepm_remote_dump, (void *)(unsigned long)t->pid);
	if (smp_call_function_single_async(cpu, csd)) {
		pr_warn("cannot ask cpu%d for a stack\n", cpu);
		return;
	}
	for (i = 0; i < 10 && csd_busy(cpu); i++)
		msleep(50);
	if (csd_busy(cpu)) {
		pr_warn("cpu%d did not answer within 500 ms: spinning with interrupts masked?\n",
			cpu);
		/* the pending request references our per-CPU data: never unload */
		if (!csd_pinned) {
			csd_pinned = true;
			__module_get(THIS_MODULE);
		}
	}
}

static void eyepm_show_task(struct task_struct *t)
{
	if (t->exit_state || (READ_ONCE(t->flags) & PF_EXITING)) {
		pr_warn("%s/%d has exited inside the callback (oops?)\n",
			t->comm, t->pid);
		return;
	}
	if (READ_ONCE(t->on_cpu) && t != current)
		eyepm_dump_running(t);
	else
		sched_show_task(t);
}

static bool task_blocked(struct task_struct *t)
{
	unsigned int state = READ_ONCE(t->__state);

	return (state & TASK_UNINTERRUPTIBLE) && !(state & TASK_NOLOAD);
}

static void eyepm_show_blocked(void)
{
	struct task_struct *g, *t;
	unsigned int n = 0, more = 0;

	pr_warn("blocked (D state) tasks:\n");
	rcu_read_lock();
	for_each_process_thread(g, t) {
		if (!task_blocked(t))
			continue;
		if (n++ < max_blocked)
			sched_show_task(t);
		else
			more++;
	}
	rcu_read_unlock();
	if (more)
		pr_warn("... and %u more blocked tasks\n", more);
}

struct eyepm_report {
	struct eyepm_ent ent;
	struct task_struct *task;	/* referenced */
	u64 age_ms;
};

static void eyepm_report_one(const struct eyepm_report *r, const char *what)
{
	const struct eyepm_ent *e = &r->ent;

	pr_warn("%s: %s %s %s %s%s running %llu ms, pid %u on cpu%u at start\n",
		what, e->drv, e->dev, phase_names[e->phase], e->info,
		pm_verb(e->event), r->age_ms, e->pid, e->cpu);
	if (r->task)
		eyepm_show_task(r->task);
}

static void eyepm_list_inflight(void)
{
	struct eyepm_ent e;
	unsigned long flags;
	u64 now = ktime_get_mono_fast_ns(), age;
	int i;

	for (i = 0; i < EYEPM_SLOTS; i++) {
		raw_spin_lock_irqsave(&eyepm_lock, flags);
		if (!slots[i].dev) {
			raw_spin_unlock_irqrestore(&eyepm_lock, flags);
			continue;
		}
		e = slots[i].ent;
		age = now - slots[i].start_ns;
		raw_spin_unlock_irqrestore(&eyepm_lock, flags);
		pr_warn("  in flight: %s %s %s %s%s for %llu ms (pid %u)\n",
			e.drv, e.dev, phase_names[e.phase], e.info,
			pm_verb(e.event), div_u64(age, NSEC_PER_MSEC), e.pid);
	}
}

static void eyepm_fatal(const char *msg)
{
	unsigned long flags;

	pr_emerg("FATAL: %s\n", msg);
	eyepm_list_inflight();
	eyepm_show_blocked();
	raw_spin_lock_irqsave(&eyepm_lock, flags);
	note_locked(panic_on_fatal ? ES_PANIC : ES_FATAL, 0, "fatal", NULL, NULL);
	rec_hdr_locked(panic_on_fatal ? EH_PANIC : EH_FATAL, msg);
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);
	if (panic_on_fatal)
		panic("eyepmwd: %s", msg);
}

static void eyepm_check(void)
{
	struct eyepm_report warn[4], fatal = {};
	unsigned int nwarn = 0, i;
	bool do_fatal = false, stall_report = false, stall_kill = false;
	u64 now = ktime_get_mono_fast_ns();
	u64 warn_ns = (u64)READ_ONCE(warn_ms) * NSEC_PER_MSEC;
	u64 fatal_ns = (u64)READ_ONCE(fatal_ms) * NSEC_PER_MSEC;
	u64 stall_ns = (u64)READ_ONCE(stall_ms) * NSEC_PER_MSEC;
	u64 quiet_ns = 0;
	unsigned long flags;
	char msg[112];
	u8 phase;

	raw_spin_lock_irqsave(&eyepm_lock, flags);
	if (!armed) {
		raw_spin_unlock_irqrestore(&eyepm_lock, flags);
		return;
	}
	for (i = 0; i < EYEPM_SLOTS; i++) {
		struct eyepm_slot *s = &slots[i];
		u64 age;

		if (!s->dev)
			continue;
		age = now - s->start_ns;
		if (warn_ns && !s->warned && age >= warn_ns && nwarn < ARRAY_SIZE(warn)) {
			s->warned = true;
			s->ent.flags |= EF_WARNED;
			rec_put_locked(&s->ent);
			nr_warned++;
			note_locked(ES_WARN, div_u64(age, NSEC_PER_SEC), s->ent.info,
				    s->ent.dev, s->ent.drv);
			warn[nwarn].ent = s->ent;
			warn[nwarn].age_ms = div_u64(age, NSEC_PER_MSEC);
			warn[nwarn].task = s->task;
			get_task_struct(s->task);
			nwarn++;
		}
		if (fatal_ns && !s->fatal && age >= fatal_ns && !do_fatal) {
			s->fatal = true;
			s->ent.flags |= EF_FATAL;
			rec_put_locked(&s->ent);
			fatal.ent = s->ent;
			fatal.age_ms = div_u64(age, NSEC_PER_MSEC);
			fatal.task = s->task;
			get_task_struct(s->task);
			do_fatal = true;
		}
	}
	/*
	 * A suspend that stops producing events with nothing in flight is
	 * stuck between callbacks: a notifier, the freezer, wait_for_device_probe()
	 * at the start of dpm_prepare, or an async wait. The pm_test delay and
	 * the freezer timeout are shorter than sensible warn and fatal values.
	 * The sleep itself (machine_suspend) and hibernation are exempt.
	 */
	if (arm_is_suspend && !in_sleep && !nr_inflight && stall_ns) {
		quiet_ns = now - last_event_ns;
		if (quiet_ns >= stall_ns && !stall_warned) {
			stall_warned = true;
			stall_report = true;
			nr_warned++;
			note_locked(ES_STALL, div_u64(quiet_ns, NSEC_PER_SEC),
				    phase_names[cur_phase], NULL, NULL);
			rec_hdr_locked(EH_WARNED, "no progress");
		}
		if (fatal_ns && quiet_ns >= max(fatal_ns, stall_ns) && !stall_fatal) {
			stall_fatal = true;
			stall_kill = true;
		}
	}
	if (nwarn)
		rec_hdr_locked(EH_WARNED, warn[0].ent.dev);
	phase = cur_phase;
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);

	for (i = 0; i < nwarn; i++) {
		eyepm_report_one(&warn[i], "slow callback");
		put_task_struct(warn[i].task);
	}
	if (stall_report) {
		pr_warn("no PM progress for %llu ms in %s with no callback in flight\n",
			div_u64(quiet_ns, NSEC_PER_MSEC), phase_names[phase]);
		eyepm_show_blocked();
	}
	if (do_fatal) {
		eyepm_report_one(&fatal, "stuck callback");
		snprintf(msg, sizeof(msg), "%s %s stuck in %s %s%s for %llu ms",
			 fatal.ent.drv, fatal.ent.dev, phase_names[fatal.ent.phase],
			 fatal.ent.info, pm_verb(fatal.ent.event), fatal.age_ms);
		put_task_struct(fatal.task);
		eyepm_fatal(msg);
	} else if (stall_kill) {
		snprintf(msg, sizeof(msg), "no PM progress for %llu ms in %s",
			 div_u64(quiet_ns, NSEC_PER_MSEC), phase_names[phase]);
		eyepm_fatal(msg);
	}
}

static void eyepm_work_fn(struct work_struct *w)
{
	if (atomic_cmpxchg(&checking, 0, 1))
		return;		/* another CPU is checking */
	eyepm_check();
	atomic_set(&checking, 0);
}

static enum hrtimer_restart eyepm_tick(struct hrtimer *t)
{
	if (!READ_ONCE(armed))
		return HRTIMER_NORESTART;
	queue_work_on(smp_processor_id(), system_highpri_wq,
		      this_cpu_ptr(&eyepm_work));
	hrtimer_forward_now(t, ms_to_ktime(poll_ms));
	return HRTIMER_RESTART;
}

static void eyepm_ticks_init(void)
{
	int cpu;

	INIT_WORK(&arm_work, eyepm_arm_work);
	for_each_possible_cpu(cpu) {
		INIT_WORK(per_cpu_ptr(&eyepm_work, cpu), eyepm_work_fn);
		hrtimer_setup(per_cpu_ptr(&eyepm_hrt, cpu), eyepm_tick,
			      CLOCK_MONOTONIC, HRTIMER_MODE_REL_PINNED_HARD);
	}
}

static void eyepm_ticks_stop(void)
{
	int cpu;

	WRITE_ONCE(armed, false);
	cancel_work_sync(&arm_work);
	for_each_possible_cpu(cpu) {
		hrtimer_cancel(per_cpu_ptr(&eyepm_hrt, cpu));
		cancel_work_sync(per_cpu_ptr(&eyepm_work, cpu));
	}
}

/* ---- recorder setup and previous-boot report --------------------------- */

static void rec_report_previous(const void *buf, size_t size)
{
	const struct eyepm_hdr *h = buf;
	const struct eyepm_ent *ents = buf + EYEPM_HDR_SIZE;
	const u8 *p = buf;
	size_t zero = 0, i;
	u32 nr, valid = 0, open = 0, shown = 0;
	u64 maxseq = 0, s;

	for (i = 0; i < size; i++)
		zero += !p[i];
	if (h->magic != EYEPM_MAGIC || h->version != EYEPM_VERSION ||
	    h->hdr_size != EYEPM_HDR_SIZE || h->ent_size != EYEPM_ENT_SIZE ||
	    h->region_size != size) {
		pr_info("previous record: none (%s, %zu of %zu bytes zero)\n",
			zero == size ? "region zero-filled" :
			zero * 4 > size * 3 ? "mostly zero" : "contents not ours",
			zero, size);
		return;
	}
	nr = h->nr_ents;
	if (nr != (size - EYEPM_HDR_SIZE) / EYEPM_ENT_SIZE) {
		pr_info("previous record: header damaged\n");
		return;
	}
	for (i = 0; i < nr; i++) {
		struct eyepm_ent e = ents[i];
		u16 c = e.csum;

		if (!e.seq)
			continue;
		e.csum = 0;
		if (fletcher16(&e, sizeof(e)) != c)
			continue;
		valid++;
		maxseq = max(maxseq, e.seq);
	}
	pr_info("previous record: kernel %.64s, booted at %llu (wall s), %u transitions, %u warnings, state %u, last seq %llu (header %llu), %u valid entries, note \"%.112s\"\n",
		h->release, h->boot_real_s, h->transitions, h->warnings,
		h->state, maxseq, h->seq, valid, h->note);
	/* Newest first: the end of the trace and every callback left open. */
	for (s = maxseq; s && maxseq - s < nr; s--) {
		struct eyepm_ent e = ents[(s - 1) % nr];
		u16 c = e.csum;

		e.csum = 0;
		if (e.seq != s || fletcher16(&e, sizeof(e)) != c)
			continue;
		if (e.kind == EK_CB && e.state == ES_START) {
			open++;
			pr_warn("previous boot: never returned: %s %s %s %s%s (seq %llu, %llu ms before the last write)\n",
				e.drv, e.dev, phase_names[min_t(u8, e.phase, ARRAY_SIZE(phase_names) - 1)],
				e.info, pm_verb(e.event), e.seq,
				div_u64(h->updated_ns - e.t_ns, NSEC_PER_MSEC));
		} else if (shown < 6) {
			shown++;
			pr_info("previous boot: seq %llu kind %u state %u %s %s %s %u us err %d\n",
				e.seq, e.kind, e.state, e.info, e.drv, e.dev,
				e.dur_us, e.err);
		}
		if (open >= 16)
			break;
	}
}

static int rec_setup(void)
{
	phys_addr_t start, size;
	struct page **pages;
	unsigned int i, npages;
	struct eyepm_hdr *h;

	if (!reserve_mem_find_by_name(region, &start, &size)) {
		pr_err("no reserve_mem region \"%s\"; boot with reserve_mem=2M:16K:%s\n",
		       region, region);
		return -ENOENT;
	}
	if (!PAGE_ALIGNED(start) || size < PAGE_SIZE) {
		pr_err("region %s at %pa size %pa is not page aligned\n", region,
		       &start, &size);
		return -EINVAL;
	}
	size = round_down(size, PAGE_SIZE);
	if (size < EYEPM_HDR_SIZE + 64 * EYEPM_ENT_SIZE)
		return -EINVAL;
	npages = size >> PAGE_SHIFT;
	pages = kvmalloc_array(npages, sizeof(*pages), GFP_KERNEL);
	if (!pages)
		return -ENOMEM;
	for (i = 0; i < npages; i++)
		pages[i] = pfn_to_page(PHYS_PFN(start) + i);
	/* Like ramoops: write-combined alias of reserved RAM. */
	rec.base = vmap(pages, npages, VM_MAP | VM_IOREMAP,
			pgprot_writecombine(PAGE_KERNEL));
	kvfree(pages);
	if (!rec.base)
		return -ENOMEM;
	rec.phys = start;
	rec.size = size;
	rec.prev = vmalloc(size);
	if (!rec.prev) {
		vunmap(rec.base);
		rec.base = NULL;
		return -ENOMEM;
	}
	memcpy(rec.prev, rec.base, size);
	rec.prev_blob.data = rec.prev;
	rec.prev_blob.size = size;
	pr_info("recorder \"%s\" at %pa, %llu KiB\n", region, &start,
		(unsigned long long)(size >> 10));
	rec_report_previous(rec.prev, size);
	if (!record)
		return 0;

	memset(rec.base, 0, size);
	h = rec.base;
	h->magic = EYEPM_MAGIC;
	h->version = EYEPM_VERSION;
	h->hdr_size = EYEPM_HDR_SIZE;
	h->ent_size = EYEPM_ENT_SIZE;
	h->nr_ents = (size - EYEPM_HDR_SIZE) / EYEPM_ENT_SIZE;
	h->region_size = size;
	h->phys = start;
	h->boot_real_s = ktime_get_real_seconds() - ktime_get_boottime_seconds();
	strscpy(h->release, init_utsname()->release, sizeof(h->release));
	wmb();
	rec.hdr = h;
	rec.nr = h->nr_ents;
	rec.seq = 0;
	rec.ents = rec.base + EYEPM_HDR_SIZE;
	return 0;
}

static void rec_teardown(void)
{
	if (rec.base)
		vunmap(rec.base);
	vfree(rec.prev);
	memset(&rec, 0, sizeof(rec));
}

/* ---- debugfs ----------------------------------------------------------- */

static int status_show(struct seq_file *m, void *v)
{
	struct eyepm_ent e;
	unsigned long flags;
	u64 now = ktime_get_mono_fast_ns(), age;
	int i;

	raw_spin_lock_irqsave(&eyepm_lock, flags);
	seq_printf(m, "armed %d suspend %d in_sleep %d phase %s for %llu ms transitions %u callbacks %u errors %u warned %u inflight %u overflow %u\n",
		   armed, arm_is_suspend, in_sleep, phase_names[cur_phase],
		   armed ? div_u64(now - phase_ns, NSEC_PER_MSEC) : 0,
		   transitions, nr_callbacks, nr_errors, nr_warned, nr_inflight,
		   slot_overflow);
	seq_printf(m, "warn_ms %u stall_ms %u fatal_ms %u panic_on_fatal %d panic_timeout %d\n",
		   warn_ms, stall_ms, fatal_ms, panic_on_fatal, panic_timeout);
	if (rec.base)
		seq_printf(m, "recorder %s phys %pa size %zu entries %u seq %llu recording %d\n",
			   region, &rec.phys, rec.size, rec.nr, rec.seq, !!rec.ents);
	for (i = 0; i < EYEPM_TOP && top[i].dur_us; i++)
		seq_printf(m, "slowest %s %s %s %s%u us err %d\n", top[i].drv,
			   top[i].dev, phase_names[top[i].phase], top[i].info,
			   top[i].dur_us, top[i].err);
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);

	for (i = 0; i < EYEPM_SLOTS; i++) {
		raw_spin_lock_irqsave(&eyepm_lock, flags);
		if (!slots[i].dev) {
			raw_spin_unlock_irqrestore(&eyepm_lock, flags);
			continue;
		}
		e = slots[i].ent;
		age = now - slots[i].start_ns;
		raw_spin_unlock_irqrestore(&eyepm_lock, flags);
		seq_printf(m, "inflight %s %s %s %s%s %llu ms pid %u\n", e.drv,
			   e.dev, phase_names[e.phase], e.info, pm_verb(e.event),
			   div_u64(age, NSEC_PER_MSEC), e.pid);
	}
	return 0;
}
DEFINE_SHOW_ATTRIBUTE(status);

static ssize_t note_write(struct file *f, const char __user *ubuf, size_t len,
			  loff_t *ppos)
{
	char buf[64];
	size_t n = min(len, sizeof(buf) - 1);
	unsigned long flags;

	if (copy_from_user(buf, ubuf, n))
		return -EFAULT;
	buf[n] = 0;
	strim(buf);
	raw_spin_lock_irqsave(&eyepm_lock, flags);
	/* the text goes into dev (40) and info (24) */
	note_locked(ES_USER, 0, strlen(buf) > 39 ? buf + 39 : "", buf, "user");
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);
	return len;
}

static const struct file_operations note_fops = {
	.owner = THIS_MODULE,
	.write = note_write,
};

/* ---- init/exit --------------------------------------------------------- */

static void find_tp(struct tracepoint *tp, void *priv)
{
	if (!strcmp(tp->name, "device_pm_callback_start"))
		tp_start = tp;
	else if (!strcmp(tp->name, "device_pm_callback_end"))
		tp_end = tp;
	else if (!strcmp(tp->name, "suspend_resume"))
		tp_phase = tp;
}

static void eyepm_unprobe(void)
{
	if (tp_phase)
		tracepoint_probe_unregister(tp_phase, probe_phase, NULL);
	if (tp_end)
		tracepoint_probe_unregister(tp_end, probe_cb_end, NULL);
	if (tp_start)
		tracepoint_probe_unregister(tp_start, probe_cb_start, NULL);
	tracepoint_synchronize_unregister();
}

static int __init eyepm_init(void)
{
	unsigned long flags;
	int ret;

	poll_ms = clamp(poll_ms, 50U, 5000U);
	for_each_kernel_tracepoint(find_tp, NULL);
	if (!tp_start || !tp_end || !tp_phase) {
		pr_err("power tracepoints not found (CONFIG_TRACEPOINTS/PM_SLEEP?)\n");
		return -ENOENT;
	}
	if (region && *region) {
		ret = rec_setup();
		if (ret)
			return ret;
	}
	eyepm_ticks_init();
	ret = register_pm_notifier(&pm_first_nb);
	if (ret)
		goto err_rec;
	ret = register_pm_notifier(&pm_last_nb);
	if (ret)
		goto err_nb1;
	ret = tracepoint_probe_register(tp_start, probe_cb_start, NULL);
	if (!ret)
		ret = tracepoint_probe_register(tp_end, probe_cb_end, NULL);
	if (!ret)
		ret = tracepoint_probe_register(tp_phase, probe_phase, NULL);
	if (ret)
		goto err_probes;

	raw_spin_lock_irqsave(&eyepm_lock, flags);
	note_locked(ES_LOAD, 0, "load", init_utsname()->release, NULL);
	raw_spin_unlock_irqrestore(&eyepm_lock, flags);

	dbg_dir = debugfs_create_dir("eyepmwd", NULL);
	debugfs_create_file("status", 0400, dbg_dir, NULL, &status_fops);
	debugfs_create_file("note", 0200, dbg_dir, NULL, &note_fops);
	if (rec.prev)
		debugfs_create_blob("previous", 0400, dbg_dir, &rec.prev_blob);

	pr_info("watching device PM callbacks: warn %u ms, fatal %u ms%s, recorder %s\n",
		warn_ms, fatal_ms, panic_on_fatal ? " then panic" : "",
		rec.ents ? region : rec.base ? "read-only" : "off");
	if (panic_on_fatal && panic_timeout <= 0)
		pr_warn("kernel.panic is %d: a fatal stall will halt instead of restarting\n",
			panic_timeout);
	return 0;

err_probes:
	eyepm_unprobe();
	unregister_pm_notifier(&pm_last_nb);
err_nb1:
	unregister_pm_notifier(&pm_first_nb);
	eyepm_ticks_stop();
err_rec:
	rec_teardown();
	return ret;
}

static void __exit eyepm_exit(void)
{
	int cpu, i;

	debugfs_remove_recursive(dbg_dir);
	eyepm_unprobe();
	unregister_pm_notifier(&pm_last_nb);
	unregister_pm_notifier(&pm_first_nb);
	eyepm_ticks_stop();
	for_each_possible_cpu(cpu)
		for (i = 0; i < 20 && csd_busy(cpu); i++)
			msleep(50);
	rec_teardown();
}

module_init(eyepm_init);
module_exit(eyepm_exit);
MODULE_DESCRIPTION("Device PM watchdog and reset-surviving flight recorder");
MODULE_LICENSE("GPL");
