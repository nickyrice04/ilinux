/* hyprshm: keep Hyprland alive when /dev/shm is full.
 *
 * Hyprland writes keyboard maps into files made with shm_open(). Those live in /dev/shm, which every
 * program shares. When it is full, the write raises SIGBUS and the session dies (21 December 2026).
 * Loaded into Hyprland only, this gives it private memory files (memfd) instead. They have the same
 * type and behaviour, but no shared size limit. If anything is unusual it uses the original calls.
 *
 * It also returns programs that Hyprland starts to the normal kill score, so that protecting the
 * compositor does not protect a runaway application, and it does not pass itself on to them. */
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <pthread.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#ifndef MFD_NOEXEC_SEAL
#define MFD_NOEXEC_SEAL 8U
#endif
#define SLOTS 16
#define APP_SCORE "200" /* what systemd gives every other program in the session */

static int active;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static struct { char name[256]; int fd; } slot[SLOTS]; /* names created and not yet unlinked */

static void in_child(void) {
  int fd = open("/proc/self/oom_score_adj", O_WRONLY | O_CLOEXEC);
  if (fd >= 0) { if (write(fd, APP_SCORE, sizeof APP_SCORE - 1) < 0) {} close(fd); }
}

__attribute__((constructor)) static void start(void) {
  char exe[256]; ssize_t n = readlink("/proc/self/exe", exe, sizeof exe - 1);
  if (n <= 0) return;
  exe[n] = 0;
  const char *base = strrchr(exe, '/');
  if (!base || strcmp(base + 1, "Hyprland")) return;
  active = 1;
  unsetenv("LD_PRELOAD");
  pthread_atfork(NULL, NULL, in_child);
}

int shm_open(const char *name, int flags, mode_t mode) {
  static int (*real)(const char *, int, mode_t);
  if (!real) real = (int (*)(const char *, int, mode_t))dlsym(RTLD_NEXT, "shm_open");
  if (active && name && strlen(name) < sizeof slot[0].name) {
    int fd = -1, i;
    pthread_mutex_lock(&lock);
    if ((flags & (O_CREAT | O_EXCL | O_RDWR)) == (O_CREAT | O_EXCL | O_RDWR)) {
      for (i = 0; i < SLOTS && slot[i].name[0]; i++) {}
      if (i < SLOTS) {
        fd = memfd_create("hyprland-shm", MFD_CLOEXEC | MFD_NOEXEC_SEAL);
        if (fd >= 0) { strcpy(slot[i].name, name); slot[i].fd = fd; }
      }
    } else if (!(flags & O_CREAT)) {
      for (i = 0; i < SLOTS; i++) if (slot[i].name[0] && !strcmp(slot[i].name, name)) {
        char path[40]; snprintf(path, sizeof path, "/proc/self/fd/%d", slot[i].fd);
        fd = open(path, (flags & (O_ACCMODE | O_TRUNC)) | O_CLOEXEC);
        break;
      }
    }
    pthread_mutex_unlock(&lock);
    if (fd >= 0) return fd;
  }
  if (!real) { errno = ENOSYS; return -1; }
  return real(name, flags, mode);
}

int shm_unlink(const char *name) {
  static int (*real)(const char *);
  if (!real) real = (int (*)(const char *))dlsym(RTLD_NEXT, "shm_unlink");
  if (active && name) {
    int hit = 0;
    pthread_mutex_lock(&lock);
    for (int i = 0; i < SLOTS; i++) if (slot[i].name[0] && !strcmp(slot[i].name, name)) { slot[i].name[0] = 0; hit = 1; }
    pthread_mutex_unlock(&lock);
    if (hit) return 0;
  }
  if (!real) { errno = ENOSYS; return -1; }
  return real(name);
}
