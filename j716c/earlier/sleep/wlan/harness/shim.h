/* SPDX-License-Identifier: GPL-2.0-only */
/*
 * Host stand-ins for the kernel API used by the T6050 power-save decision
 * code (extracted verbatim by extract_ps.py). Single-threaded and
 * deterministic: time is a simulated microsecond clock, jiffies follow it at
 * HZ=1000 (build 58's CONFIG_HZ), and the one delayed work runs only when the
 * caller (KUnit runner or replay engine) lets due work run.
 *
 * Workqueue semantics kept from the kernel:
 *  - mod_delayed_work() queues idle work or re-times pending work;
 *  - schedule_delayed_work() leaves pending work alone (returns false);
 *  - work clears its pending state before it runs, so it may requeue itself;
 *  - cancel_delayed_work_sync() drops pending work;
 *  - flush_delayed_work() runs pending work now.
 * Locks are checked, not modelled: taking a held lock or releasing a free one
 * is a harness failure.
 */
#ifndef WLAN_SHIM_H
#define WLAN_SHIM_H

#include <errno.h>
#include <limits.h>
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;

#define HZ 1000
#define GFP_KERNEL 0

extern unsigned long jiffies;
extern unsigned long long shim_now_us;	/* simulated clock */
extern unsigned long shim_jiffies0;	/* jiffies at shim_now_us == 0 */
void shim_fail(const char *what);

#define msecs_to_jiffies(m) ((unsigned long)(m) * HZ / 1000)
#define time_after(a, b) ((long)((b) - (a)) < 0)
#define time_before(a, b) time_after(b, a)
#define time_after_eq(a, b) ((long)((a) - (b)) >= 0)
#define time_before_eq(a, b) time_after_eq(b, a)

#define READ_ONCE(x) (*(volatile __typeof__(x) *)&(x))
#define WRITE_ONCE(x, v) (*(volatile __typeof__(x) *)&(x) = (v))
#define smp_mb() __atomic_thread_fence(__ATOMIC_SEQ_CST)
#define BIT(n) (1UL << (n))
#define container_of(ptr, type, member) \
	((type *)((char *)(ptr) - offsetof(type, member)))
/* As the kernel allows a non-negative constant beside an unsigned value. */
#define min(a, b) ({ __typeof__((a) + (b)) _ma = (a), _mb = (b); \
		     _ma < _mb ? _ma : _mb; })

typedef struct { int counter; } atomic_t;
static inline int atomic_read(const atomic_t *v)
{ return __atomic_load_n(&v->counter, __ATOMIC_SEQ_CST); }
static inline void atomic_set(atomic_t *v, int i)
{ __atomic_store_n(&v->counter, i, __ATOMIC_SEQ_CST); }
static inline int atomic_xchg(atomic_t *v, int i)
{ return __atomic_exchange_n(&v->counter, i, __ATOMIC_SEQ_CST); }
static inline int atomic_fetch_or(int i, atomic_t *v)
{ return __atomic_fetch_or(&v->counter, i, __ATOMIC_SEQ_CST); }

typedef struct { int held; } spinlock_t;
struct mutex { int held; };
#define spin_lock_init(l) ((l)->held = 0)
static inline void shim_take(int *held, const char *what)
{ if (*held) shim_fail(what); *held = 1; }
static inline void shim_drop(int *held, const char *what)
{ if (!*held) shim_fail(what); *held = 0; }
#define spin_lock_bh(l) shim_take(&(l)->held, "spin_lock_bh: already held")
#define spin_unlock_bh(l) shim_drop(&(l)->held, "spin_unlock_bh: not held")
#define spin_lock(l) shim_take(&(l)->held, "spin_lock: already held")
#define spin_unlock(l) shim_drop(&(l)->held, "spin_unlock: not held")
#define mutex_lock(m) shim_take(&(m)->held, "mutex_lock: already held")
#define mutex_unlock(m) shim_drop(&(m)->held, "mutex_unlock: not held")

struct work_struct { void (*func)(struct work_struct *work); };
struct delayed_work {
	struct work_struct work;
	bool pending, running;
	unsigned long long ready_us;	/* when pending work runs */
	unsigned long queued, runs;	/* statistics */
};
struct workqueue_struct { int unused; };
extern struct workqueue_struct *system_percpu_wq;

#define INIT_DELAYED_WORK(dw, fn) \
	do { memset((dw), 0, sizeof(*(dw))); (dw)->work.func = (fn); } while (0)
static inline struct delayed_work *to_delayed_work(struct work_struct *w)
{ return container_of(w, struct delayed_work, work); }

bool mod_delayed_work(struct workqueue_struct *wq, struct delayed_work *dw,
		      unsigned long delay);
bool schedule_delayed_work(struct delayed_work *dw, unsigned long delay);
bool cancel_delayed_work_sync(struct delayed_work *dw);
bool flush_delayed_work(struct delayed_work *dw);
/* Run dw if it is pending and due at shim_now_us; true if it ran. */
bool shim_run_if_due(struct delayed_work *dw);

/* Data paths and firmware, provided by the KUnit runner or the replay. */
struct net_device_stats { unsigned long rx_packets, tx_packets; };
struct centauri_t6050_wifi;
static void data_counters_read(struct centauri_t6050_wifi *wifi,
			       struct net_device_stats *counters);
static int command(struct centauri_t6050_wifi *wifi, u32 id, const void *payload,
		   size_t size);

/* cfg80211 side of wifi_power_mgmt(). */
struct wiphy { void *priv; };
struct net_device { int unused; };
static inline void *wiphy_priv(struct wiphy *wiphy) { return wiphy->priv; }

#define ETH_ALEN 6
#define __aligned(x) __attribute__((aligned(x)))
static inline bool is_multicast_ether_addr(const u8 *addr) { return addr[0] & 1; }

#endif
