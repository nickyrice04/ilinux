// SPDX-License-Identifier: MIT
// Keyboard light off after a short time without input, back on the first key
// or touch. Event driven: no wakeups while idle, five one-second checks after
// a wake. SIGUSR1: the lid closed, dark until SIGUSR2. Based on ../../../../dim/dim.c.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdlib.h>
#include <string.h>
#include <sys/file.h>
#include <sys/signalfd.h>
#include <sys/wait.h>
#include <unistd.h>
#include <wayland-client.h>
#include "idle.h"
#include "policy.h"

#define LED "/sys/class/leds/kbd_backlight/"
static char record[PATH_MAX];

static int number(const char *path) {
    FILE *f = fopen(path, "re");
    int n, ok = 0;
    if (!f) return -1;
    ok = fscanf(f, "%d", &n);
    fclose(f);
    return ok == 1 ? n : -1;
}
static int level_get(void) { return number(LED "brightness"); }

// brightnessctl asks logind, so no root and no udev rule are needed.
static int level_set(int level) {
    char arg[16];
    snprintf(arg, sizeof(arg), "%d", level);
    pid_t pid = fork();
    if (pid == 0) {
        sigset_t none;
        sigemptyset(&none);
        sigprocmask(SIG_SETMASK, &none, NULL);
        alarm(3);
        execl("/usr/bin/brightnessctl", "brightnessctl", "-q", "-d", "kbd_backlight", "set", arg, (char *)NULL);
        _exit(127);
    }
    int st;
    if (pid < 0 || waitpid(pid, &st, 0) != pid || !WIFEXITED(st) || WEXITSTATUS(st)) return -1;
    return level_get() == level ? 0 : -1;
}
static void remember(int level) {
    if (level <= 0) { unlink(record); return; }
    FILE *f = fopen(record, "we");
    if (f) { fprintf(f, "%d\n", level); fclose(f); }
}

struct app {
    struct light light;
    struct wl_seat *seat;
    struct ext_idle_notifier_v1 *notifier;
    uint32_t seat_id, notifier_id;
    bool lost;
};
static void global(void *p, struct wl_registry *r, uint32_t id, const char *name, uint32_t version) {
    struct app *a = p;
    if (!a->notifier && !strcmp(name, ext_idle_notifier_v1_interface.name)) {
        a->notifier_id = id;
        a->notifier = wl_registry_bind(r, id, &ext_idle_notifier_v1_interface, version < 2 ? version : 2);
    } else if (!a->seat && !strcmp(name, wl_seat_interface.name)) {
        a->seat_id = id;
        a->seat = wl_registry_bind(r, id, &wl_seat_interface, 1);
    }
}
static void removed(void *p, struct wl_registry *r, uint32_t id) {
    struct app *a = p;
    (void)r;
    if (id == a->seat_id || id == a->notifier_id) a->lost = true;
}
static void idled(void *p, struct ext_idle_notification_v1 *n) { (void)n; light_off(&((struct app *)p)->light); }
static void resumed(void *p, struct ext_idle_notification_v1 *n) { (void)n; light_on(&((struct app *)p)->light); }
static const struct wl_registry_listener registry_cb = {global, removed};
static const struct ext_idle_notification_v1_listener idle_cb = {idled, resumed};

static int monitor(struct app *a, int signals, unsigned seconds) {
    struct wl_display *d = wl_display_connect(NULL);
    if (!d) { perror("Wayland connection"); return 1; }
    int status = 1;
    struct ext_idle_notification_v1 *n = NULL;
    struct wl_registry *r = wl_display_get_registry(d);
    if (!r || wl_registry_add_listener(r, &registry_cb, a) < 0 || wl_display_roundtrip(d) < 0 ||
        !a->seat || !a->notifier) {
        fputs("Wayland seat or idle notification unavailable\n", stderr);
        goto done;
    }
    // Input only: a playing video should not keep the keys lit.
    n = wl_proxy_get_version((struct wl_proxy *)a->notifier) >= 2
        ? ext_idle_notifier_v1_get_input_idle_notification(a->notifier, seconds * 1000, a->seat)
        : ext_idle_notifier_v1_get_idle_notification(a->notifier, seconds * 1000, a->seat);
    if (!n || ext_idle_notification_v1_add_listener(n, &idle_cb, a) < 0) goto done;
    printf("%s, off after %u s without input\n", a->light.apply ? "Active" : "Dry run", seconds);
    struct pollfd f[] = {{wl_display_get_fd(d), POLLIN, 0}, {signals, POLLIN, 0}};
    while (!a->lost) {
        f[0].events = POLLIN;
        if (wl_display_flush(d) < 0) {
            if (errno != EAGAIN) break;
            f[0].events |= POLLOUT;
        }
        int k = poll(f, 2, a->light.recheck ? 1000 : -1);
        if (k < 0 && errno == EINTR) continue;
        if (k < 0) break;
        if (k == 0) { light_check(&a->light); continue; }
        if (f[1].revents) {
            struct signalfd_siginfo s;
            if (read(signals, &s, sizeof(s)) == sizeof(s) && (s.ssi_signo == SIGUSR1 || s.ssi_signo == SIGUSR2)) {
                (s.ssi_signo == SIGUSR1 ? light_hold : light_release)(&a->light);
                continue;
            }
            status = 0;
            break;
        }
        if (f[0].revents & (POLLERR | POLLHUP | POLLNVAL)) break;
        if ((f[0].revents & POLLIN) && wl_display_dispatch(d) < 0) break;
    }
done:
    a->light.held = false;
    light_on(&a->light);
    if (n) ext_idle_notification_v1_destroy(n);
    if (a->seat) wl_seat_destroy(a->seat);
    if (a->notifier) ext_idle_notifier_v1_destroy(a->notifier);
    if (r) wl_registry_destroy(r);
    wl_display_disconnect(d);
    return a->light.before ? 1 : status;
}

int main(int argc, char **argv) {
    struct app a = {0};
    long seconds = 30;
    setvbuf(stdout, NULL, _IOLBF, 0);
    for (int i = 1; i < argc; i++) {
        char *end = "x";
        if (!strcmp(argv[i], "--apply")) a.light.apply = true;
        else if (!strcmp(argv[i], "--timeout") && i + 1 < argc && (seconds = strtol(argv[++i], &end, 10)) >= 5 &&
                 seconds <= 3600 && !*end) continue;
        else {
            puts("Usage: eyelinux-kbdlight [--apply] [--timeout 5-3600]\nDry run without --apply.");
            return strcmp(argv[i], "--help") ? 2 : 0;
        }
    }
    const char *run = getenv("XDG_RUNTIME_DIR");
    char lock[PATH_MAX];
    if (!run || *run != '/' || number(LED "max_brightness") <= 0 ||
        snprintf(record, sizeof(record), "%s/eyelinux-kbdlight.level", run) >= (int)sizeof(record) ||
        snprintf(lock, sizeof(lock), "%s/eyelinux-kbdlight.lock", run) >= (int)sizeof(lock)) {
        fputs("Need a user session and a keyboard light\n", stderr);
        return 1;
    }
    if (a.light.apply) {
        int fd = open(lock, O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600);
        if (fd < 0 || flock(fd, LOCK_EX | LOCK_NB) < 0) { perror("Already running"); return 1; }
        // A killed instance left the light off: bring it back.
        int left = number(record);
        if (left > 0 && level_get() == 0) level_set(left);
        unlink(record);
    }
    sigset_t set;
    sigemptyset(&set);
    sigaddset(&set, SIGUSR1); sigaddset(&set, SIGUSR2);
    sigaddset(&set, SIGINT); sigaddset(&set, SIGHUP); sigaddset(&set, SIGTERM); sigaddset(&set, SIGPIPE);
    sigprocmask(SIG_BLOCK, &set, NULL);
    int signals = signalfd(-1, &set, SFD_CLOEXEC);
    return signals < 0 ? 1 : monitor(&a, signals, (unsigned)seconds);
}
