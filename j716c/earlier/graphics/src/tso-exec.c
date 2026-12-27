/* tso-exec: request the Apple TSO memory model for this process (PR_SET_MEM_MODEL, Asahi/Aurora kernels),
   then exec the given command. Prints nothing on success; exits 125 if the request fails.
   Only affects the new process tree. Build: cc -O2 -o tso-exec tso-exec.c */
#include <errno.h>
#include <stdio.h>
#include <string.h>
#include <sys/prctl.h>
#include <unistd.h>
#ifndef PR_SET_MEM_MODEL
#define PR_SET_MEM_MODEL 0x4d4d444c
#endif
int main(int argc, char **argv) {
  if (argc < 2) { fprintf(stderr, "usage: tso-exec COMMAND [ARG...]\n"); return 125; }
  if (prctl(PR_SET_MEM_MODEL, 1, 0, 0, 0) != 0) { fprintf(stderr, "tso-exec: PR_SET_MEM_MODEL: %s\n", strerror(errno)); return 125; }
  execvp(argv[1], argv + 1);
  fprintf(stderr, "tso-exec: %s: %s\n", argv[1], strerror(errno));
  return 127;
}
