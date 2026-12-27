/* crashtrace.so: LD_PRELOAD fatal-signal reporter for aarch64 Linux processes where gdb cannot attach
 * (on this M5, gdb fails with "Unable to fetch SVE/SSVE vector length").
 * On SIGSEGV/SIGBUS/SIGILL/SIGFPE/SIGABRT it writes to stderr: signal, fault address, pc, lr, sp,
 * the thread name, and up to 48 frames as "library+offset (nearest dynamic symbol+delta)".
 * Then it restores the default action and re-raises, so exit status and core handling are unchanged.
 * Async-signal-safety: uses only write(2), dladdr and the libgcc unwinder (best effort in a crash).
 * CRASHTRACE_LINEBUF=1 makes stdout line buffered from process start, so diagnostic dumps written to stdout
 * (for example AGX_MESA_DEBUG=shaders) are not lost in an unflushed buffer when the process dies.
 * Build: cc -O2 -fPIC -shared -o crashtrace.so crashtrace.c -ldl */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <signal.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <ucontext.h>
#include <unistd.h>
#include <unwind.h>

static void put(const char *s) { (void)!write(2, s, strlen(s)); }
static void hex(uintptr_t v) {
  char b[19] = "0x";
  for (int i = 0; i < 16; i++) b[2 + i] = "0123456789abcdef"[(v >> (60 - 4 * i)) & 15];
  b[18] = 0;
  put(b);
}
static void dec(long v) {
  char b[24]; int i = 23; b[i] = 0;
  if (v < 0) { put("-"); v = -v; }
  do { b[--i] = '0' + v % 10; v /= 10; } while (v && i);
  put(b + i);
}
static void where(uintptr_t pc) {
  Dl_info info;
  hex(pc);
  if (dladdr((void *)pc, &info) && info.dli_fname) {
    put(" "); put(info.dli_fname); put("+"); hex(pc - (uintptr_t)info.dli_fbase);
    if (info.dli_sname) { put(" ("); put(info.dli_sname); put("+"); hex(pc - (uintptr_t)info.dli_saddr); put(")"); }
  }
  put("\n");
}
struct walk { int n; };
static _Unwind_Reason_Code step(struct _Unwind_Context *ctx, void *arg) {
  struct walk *w = arg;
  uintptr_t ip = _Unwind_GetIP(ctx);
  if (!ip || w->n >= 48) return _URC_END_OF_STACK;
  put("CRASHTRACE #"); dec(w->n++); put(" "); where(ip);
  return _URC_NO_REASON;
}
static volatile sig_atomic_t busy;
static void handler(int sig, siginfo_t *si, void *uc_) {
  if (busy++) { signal(sig, SIG_DFL); raise(sig); return; }
  ucontext_t *uc = uc_;
  char name[17] = {0};
  prctl(PR_GET_NAME, name, 0, 0, 0);
  put("CRASHTRACE signal "); dec(sig); put(" code "); dec(si->si_code); put(" addr "); hex((uintptr_t)si->si_addr);
  put(" thread "); put(name); put(" tid "); dec(gettid()); put("\n");
#if defined(__aarch64__)
  put("CRASHTRACE pc "); where(uc->uc_mcontext.pc);
  put("CRASHTRACE lr "); where(uc->uc_mcontext.regs[30]);
  put("CRASHTRACE sp "); hex(uc->uc_mcontext.sp); put("\n");
  for (int r = 0; r < 31; r++) { put("CRASHTRACE x"); dec(r); put(" "); hex(uc->uc_mcontext.regs[r]); put("\n"); }
#endif
  struct walk w = {0};
  _Unwind_Backtrace(step, &w);
  put("CRASHTRACE end\n");
  signal(sig, SIG_DFL);
  raise(sig);
}
__attribute__((constructor)) static void install(void) {
  static char stack[1 << 16];
  if (getenv("CRASHTRACE_LINEBUF")) setvbuf(stdout, NULL, _IOLBF, 0);
  stack_t ss = {.ss_sp = stack, .ss_size = sizeof stack};
  sigaltstack(&ss, NULL);
  struct sigaction sa;
  memset(&sa, 0, sizeof sa);
  sa.sa_sigaction = handler;
  sa.sa_flags = SA_SIGINFO | SA_ONSTACK;
  sigemptyset(&sa.sa_mask);
  int sigs[] = {SIGSEGV, SIGBUS, SIGILL, SIGFPE, SIGABRT};
  for (unsigned i = 0; i < sizeof sigs / sizeof *sigs; i++) sigaction(sigs[i], &sa, NULL);
}
