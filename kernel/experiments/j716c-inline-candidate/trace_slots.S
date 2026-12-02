/* SPDX-License-Identifier: MIT
 * Stage 2 owns all rows. One 128-byte row per physical affinity slot,
 * with a separate row for an unexpected cluster/core. No stack or UART.
 */
.pushsection .text,"ax"
.balign 4
#ifdef ILINUX_TRACE_FIXTURE
.global ilinux_trace_fixture
ilinux_trace_fixture:
    mov x9, x0
    mov x10, x1
    b .Ltrace_store
#else
.macro trace_hook name, phase
.global \name
\name:
    mrs x9, MPIDR_EL1
    mov x10, #\phase
    b .Ltrace_store
.endm
trace_hook ilinux_trace_reset, 0
trace_hook ilinux_trace_stack, 1
trace_hook ilinux_trace_c, 2
trace_hook ilinux_trace_initialized, 3
trace_hook ilinux_trace_before_flag, 4
trace_hook ilinux_trace_control, 5
#endif
.Ltrace_store:
    and x11, x9, #0xff
    ubfx x12, x9, #8, #8
    cmp x11, #6
    b.hs .Ltrace_unknown
    cmp x12, #3
    b.hs .Ltrace_unknown
    add x12, x12, x12, lsl #1
    add x11, x11, x12, lsl #1
    b .Ltrace_address
.Ltrace_unknown:
    mov x11, #18
.Ltrace_address:
    adrp x12, ilinux_trace_slots
    add x12, x12, :lo12:ilinux_trace_slots
    add x12, x12, x11, lsl #7
    mov w11, #1
    strb w11, [x12, x10]
    dsb sy
    ret
.popsection
