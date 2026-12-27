// Loaded into the program by the tests: a make-believe file that starts with "E61" gives error 61 when read, "D800 12.5" takes 800 ms and gives 12.5. Counts the reads.
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
ssize_t pread(int fd, void *b, size_t n, off_t o) {
    static ssize_t (*real)(int, void *, size_t, off_t); if (!real) real = dlsym(RTLD_NEXT, "pread"); ssize_t k = real(fd, b, n, o); char *c = b;
    if (k > 1 && *c == 'E') { errno = atoi(c + 1); return -1; }
    if (k > 1 && *c == 'D') { char *e; long ms = strtol(c + 1, &e, 10); usleep(ms * 1000); k -= e - c; memmove(c, e, k); }
    return k;
}
