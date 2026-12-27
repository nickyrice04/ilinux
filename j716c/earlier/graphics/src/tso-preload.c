/* tso-preload.so: request the Apple TSO memory model (PR_SET_MEM_MODEL on Asahi/Aurora kernels) from a constructor,
   before the program starts threads. Threads and fork children inherit the mode; exec resets it, so this must be
   preloaded into the translator process itself (for example box64). TSO_PRELOAD_VERBOSE=1 reports the result.
   Build: cc -O2 -fPIC -shared -o tso-preload.so tso-preload.c */
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#ifndef PR_SET_MEM_MODEL
#define PR_SET_MEM_MODEL 0x4d4d444c
#endif
#ifndef PR_GET_MEM_MODEL
#define PR_GET_MEM_MODEL 0x6d4d444c
#endif
__attribute__((constructor)) static void tso_on(void) {
  int r = prctl(PR_SET_MEM_MODEL, 1, 0, 0, 0);
  int e = errno;
  if (getenv("TSO_PRELOAD_VERBOSE"))
    fprintf(stderr, "tso-preload: set=%d (%s) mode=%d\n", r, r ? strerror(e) : "ok", prctl(PR_GET_MEM_MODEL, 0, 0, 0, 0));
}
