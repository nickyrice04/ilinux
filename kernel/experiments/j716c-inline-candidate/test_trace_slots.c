/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <string.h>
#define SMP_SHARED
#define ALIGNED(n) __attribute__((aligned(n)))
#define ILINUX_TRACE_FIXTURE 1
#include "trace_report.h"
extern void ilinux_trace_fixture(uint64_t id, unsigned phase);

int main(void)
{
    const uint64_t cluster_base[] = {0x40000, 0x40100, 0x10200};
    assert(ilinux_trace_clean());
    for (unsigned slot = 0; slot < 18; slot++) {
        for (unsigned phase = 0; phase < ILINUX_PHASES; phase++) {
            memset((void *)ilinux_trace_slots, 0, sizeof(ilinux_trace_slots));
            uint64_t id = cluster_base[slot / 6] + slot % 6;
            ilinux_trace_fixture(id, phase);
            ilinux_trace_fixture(id, phase);
            for (unsigned row = 0; row <= ILINUX_SLOTS; row++)
                for (unsigned byte = 0; byte < 128; byte++)
                    assert(ilinux_trace_slots[row][byte] == (row == slot && byte == phase));
            assert(ilinux_trace_mask(phase) == (1u << slot));
            assert(!ilinux_trace_clean());
        }
    }
    memset((void *)ilinux_trace_slots, 0, sizeof(ilinux_trace_slots));
    ilinux_trace_fixture(0x40206, 0);
    ilinux_trace_fixture(0x40300, 1);
    assert(ilinux_trace_unknown() == 3 && !ilinux_trace_clean());
    assert(ilinux_trace_mask(0) == 0 && ilinux_trace_mask(1) == 0);
    return 0;
}
