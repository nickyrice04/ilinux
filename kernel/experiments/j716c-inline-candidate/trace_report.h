/* SPDX-License-Identifier: MIT */
#define ILINUX_SLOTS 18
#define ILINUX_PHASES 6
volatile unsigned char ilinux_trace_slots[ILINUX_SLOTS + 1][128] SMP_SHARED ALIGNED(128);

static unsigned ilinux_trace_mask(unsigned phase)
{
    unsigned mask = 0;
    for (unsigned slot = 0; slot < ILINUX_SLOTS; slot++) {
        if (ilinux_trace_slots[slot][phase])
            mask |= 1u << slot;
    }
    return mask;
}

static unsigned ilinux_trace_unknown(void)
{
    unsigned phases = 0;
    for (unsigned i = 0; i < ILINUX_PHASES; i++) {
        if (ilinux_trace_slots[ILINUX_SLOTS][i])
            phases |= 1u << i;
    }
    return phases;
}

static bool ilinux_trace_clean(void)
{
    for (unsigned i = 0; i < ILINUX_PHASES; i++) {
        if (ilinux_trace_mask(i))
            return false;
    }
    return ilinux_trace_unknown() == 0;
}

#ifndef ILINUX_TRACE_FIXTURE
static void ilinux_trace_report(const char *when, bool clean)
{
    unsigned listed = 0, ack = 0, self = 0;
    bool topology = true;
    for (int i = 0; i < MAX_CPUS; i++) {
        const struct cpu_info *cpu = &cpu_info[i];
        if (!cpu->valid)
            continue;
        if (cpu->die || cpu->cluster >= 3 || cpu->core >= 6) {
            topology = false;
            continue;
        }
        unsigned bit = 1u << (cpu->cluster * 6 + cpu->core);
        if (listed & bit)
            topology = false;
        listed |= bit;
        if (i == boot_cpu_idx)
            self = bit;
        if (spin_table[i].flag)
            ack |= bit;
    }
    unsigned ctrl = ilinux_trace_mask(5);
    unsigned unknown = ilinux_trace_unknown();
    bool valid = clean && topology && listed == 0x3ffff && self && ctrl == self && !unknown;
    printf("T3 %s valid=%d list=%05x self=%05x control=%05x unknown=%02x\n",
           when, valid, listed, self, ctrl, unknown);
    printf("T3 reset=%05x stack=%05x c=%05x init=%05x preflag=%05x ack=%05x\n",
           ilinux_trace_mask(0), ilinux_trace_mask(1), ilinux_trace_mask(2),
           ilinux_trace_mask(3), ilinux_trace_mask(4), ack);
}
#endif
