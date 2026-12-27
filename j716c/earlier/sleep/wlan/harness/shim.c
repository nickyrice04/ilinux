// SPDX-License-Identifier: GPL-2.0-only
/* Clock, workqueue and failure handling behind shim.h. */
#include "shim.h"

unsigned long jiffies;
unsigned long long shim_now_us;
unsigned long shim_jiffies0;
/* Delay between queueing work with no delay and the worker running. */
unsigned long long shim_wq_latency_us = 20;

static struct workqueue_struct shim_wq;
struct workqueue_struct *system_percpu_wq = &shim_wq;

void shim_fail(const char *what)
{
	fprintf(stderr, "harness failure at t=%llu us: %s\n", shim_now_us, what);
	exit(3);
}

static unsigned long long ready_for(unsigned long delay)
{
	if (!delay)
		return shim_now_us + shim_wq_latency_us;
	/* A timer fires at the start of tick jiffies + delay. */
	return (unsigned long long)(jiffies + delay - shim_jiffies0) * (1000000ULL / HZ);
}

bool mod_delayed_work(struct workqueue_struct *wq, struct delayed_work *dw,
		      unsigned long delay)
{
	bool was = dw->pending;

	if (!wq)
		shim_fail("mod_delayed_work: no workqueue");
	dw->pending = true;
	dw->ready_us = ready_for(delay);
	dw->queued++;
	return was;
}

bool schedule_delayed_work(struct delayed_work *dw, unsigned long delay)
{
	if (dw->pending)
		return false;
	dw->pending = true;
	dw->ready_us = ready_for(delay);
	dw->queued++;
	return true;
}

bool cancel_delayed_work_sync(struct delayed_work *dw)
{
	bool was = dw->pending;

	if (dw->running)
		shim_fail("cancel_delayed_work_sync from inside the work");
	dw->pending = false;
	return was;
}

static void run(struct delayed_work *dw)
{
	dw->pending = false;
	dw->running = true;
	dw->runs++;
	dw->work.func(&dw->work);
	dw->running = false;
}

bool flush_delayed_work(struct delayed_work *dw)
{
	if (!dw->pending)
		return false;
	run(dw);
	return true;
}

bool shim_run_if_due(struct delayed_work *dw)
{
	if (!dw->pending || dw->ready_us > shim_now_us)
		return false;
	run(dw);
	return true;
}
