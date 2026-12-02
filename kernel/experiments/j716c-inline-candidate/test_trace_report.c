/* SPDX-License-Identifier: MIT
 * Exercise the same primary-side report that runs on the panel, using synthetic
 * ADT slots. Compile on the host and feed stdout to usb1_trace_panel.decode().
 */
#include <stdbool.h>
#include <stdio.h>
#define MAX_CPUS 32
#define SMP_SHARED
#define ALIGNED(n) __attribute__((aligned(n)))
static struct cpu_info { bool valid; unsigned die, cluster, core; } cpu_info[MAX_CPUS];
static struct { unsigned flag; } spin_table[MAX_CPUS];
static int boot_cpu_idx = 4;
#include "trace_report.h"

int main(void)
{
    bool clean = ilinux_trace_clean();
    for (unsigned i = 0; i < 18; i++) {
        unsigned slot = (i + 14) % 18;  /* logical ID 4 maps to physical slot 0 */
        cpu_info[i] = (struct cpu_info){true, 0, slot / 6, slot % 6};
        if (slot == 0 || slot == 17)
            spin_table[i].flag = 1;
    }
    ilinux_trace_slots[0][5] = 1;
    for (unsigned phase = 0; phase < 5; phase++)
        ilinux_trace_slots[17][phase] = 1;
    ilinux_trace_slots[1][0] = 1;
    ilinux_trace_report("end", clean);
    cpu_info[1] = cpu_info[0];   /* Duplicate physical affinity in firmware map. */
    ilinux_trace_report("late", clean);
    return 0;
}
