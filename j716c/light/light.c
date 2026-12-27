// SPDX-License-Identifier: MIT
// eyelinux-light: screen and keyboard light follow the room. policy.h decides, this file reads and writes. No root: logind sets the levels.
// While the screen is lit it wakes once a second. With the screen off, the lid closed or the owner away on battery it sleeps until the compositor or logind calls.
#define _GNU_SOURCE
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <limits.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include <sys/file.h>
#include <sys/prctl.h>
#include <sys/signalfd.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>
#include <systemd/sd-bus.h>
#include <wayland-client.h>
#include "idle.h"
#include "power.h"
#include "policy.h"

static const char *subsystem[DEVS] = { "backlight", "leds" }, *device[DEVS] = { "apple-panel-bl", "kbd_backlight" };
static const char *root = "";                   // tests only: a make-believe /sys. Then logind is only used where the test provides one
static char curve_file[PATH_MAX], conf_file[PATH_MAX], held_file[PATH_MAX], awake_file[PATH_MAX], output_name[32] = "eDP-1";
static sd_bus *bus; static struct autolight al; static int level_fd[DEVS] = { -1, -1 }, lux_fd = -1;

static double now(void) { struct timespec t; clock_gettime(CLOCK_BOOTTIME, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void note(const char *f, ...) { va_list v; va_start(v, f); vprintf(f, v); va_end(v); putchar('\n'); }
static __attribute__((format(printf, 2, 3))) const char *path(char *b, const char *f, ...) { va_list v; va_start(v, f); int n = snprintf(b, PATH_MAX, "%s", root); vsnprintf(b + n, PATH_MAX - n, f, v); va_end(v); return b; }
static bool number(int fd, double *v) { char b[64], *end; ssize_t n = pread(fd, b, sizeof b - 1, 0); if (n <= 0) return false; b[n] = 0; *v = strtod(b, &end); return end != b; }
static int file_number(const char *p) { int fd = open(p, O_RDONLY | O_CLOEXEC); double v = -1; if (fd < 0) return -1; if (!number(fd, &v)) v = -1; close(fd); return (int)v; }

static int get_level(int d) {
    char p[PATH_MAX]; double v;
    if (level_fd[d] < 0) level_fd[d] = open(path(p, "/sys/class/%s/%s/brightness", subsystem[d], device[d]), O_RDONLY | O_CLOEXEC);
    return level_fd[d] >= 0 && number(level_fd[d], &v) ? (int)v : -1;
}
static int set_level(int d, int level) {
    char p[PATH_MAX], b[16]; int fd = open(path(p, "/sys/class/%s/%s/brightness", subsystem[d], device[d]), O_WRONLY | O_CLOEXEC);
    if (fd >= 0) { int n = snprintf(b, sizeof b, "%d\n", level); ssize_t w = write(fd, b, n); close(fd); return w == n ? 0 : -1; }
    if (!bus) return -1;
    // The answer comes after the write, so that reading the level back is reliable.
    sd_bus_error e = SD_BUS_ERROR_NULL;
    int r = sd_bus_call_method(bus, "org.freedesktop.login1", "/org/freedesktop/login1/session/auto", "org.freedesktop.login1.Session", "SetBrightness", &e, NULL, "ssu", subsystem[d], device[d], (uint32_t)level);
    if (r < 0) note("logind: %s", e.message ? e.message : strerror(-r));
    sd_bus_error_free(&e); return r < 0 ? -1 : 0;
}
static double read_lux(void) {
    double v;
    if (lux_fd < 0) {
        char p[PATH_MAX], b[32]; DIR *dir = opendir(path(p, "/sys/bus/iio/devices")); struct dirent *e;
        while (dir && lux_fd < 0 && (e = readdir(dir))) {
            if (e->d_name[0] == '.') continue;
            int fd = open(path(p, "/sys/bus/iio/devices/%s/name", e->d_name), O_RDONLY | O_CLOEXEC); ssize_t n = fd < 0 ? -1 : read(fd, b, sizeof b - 1); if (fd >= 0) close(fd);
            if (n > 0) { b[n] = 0; b[strcspn(b, "\n")] = 0; if (!strcmp(b, "aop-sensors-als")) lux_fd = open(path(p, "/sys/bus/iio/devices/%s/in_illuminance_input", e->d_name), O_RDONLY | O_CLOEXEC); }
        }
        if (dir) closedir(dir);
        if (lux_fd < 0) return NAN;
    }
    if (number(lux_fd, &v)) return v;
    if (errno == ENODEV || errno == EBADF) { close(lux_fd); lux_fd = -1; }
    return NAN;
}
static bool keys_held(void) { return access(held_file, F_OK) == 0; }
static bool dimmer_may_act(void) { char p[PATH_MAX]; return file_number(path(p, "/sys/class/power_supply/macsmc-ac/online")) == 0 && access(awake_file, F_OK) != 0; }

// The owner's curve: two lines, "screen" and "keys", each with the level for 0.1 lux, then every tenth of a decade up to 100000 lux.
static void save_curves(void) {
    char t[PATH_MAX + 8]; snprintf(t, sizeof t, "%s.new", curve_file); FILE *f = fopen(t, "we"); if (!f) { note("Cannot save %s", curve_file); return; }
    for (int d = 0; d < DEVS; d++) { fputs(d == SCREEN ? "screen" : "keys", f); for (int i = 0; i < BINS; i++) fprintf(f, " %.2f", d == SCREEN ? exp(al.curve[d][i]) : al.curve[d][i]); fputc('\n', f); }
    bool good = !ferror(f); if (fclose(f) || !good || rename(t, curve_file)) { note("Cannot save %s", curve_file); unlink(t); }
}
static void load_curves(void) {
    double c[DEVS][BINS]; char w[16]; bool good = true; FILE *f = fopen(curve_file, "re"); if (!f) return;
    for (int d = 0; d < DEVS && good; d++) {
        good = fscanf(f, "%15s", w) == 1 && !strcmp(w, d == SCREEN ? "screen" : "keys");
        for (int i = 0; i < BINS && good; i++) { good = fscanf(f, "%lf", &c[d][i]) == 1 && c[d][i] >= (d == SCREEN ? FLOOR - .1 : 0) && c[d][i] <= al.max[d] && (d == KEYS || !i || c[d][i] >= c[d][i - 1] - .011); }
    }
    fclose(f); if (!good) { note("%s is damaged. Starting afresh", curve_file); return; }
    for (int i = 0; i < BINS; i++) { al.curve[SCREEN][i] = log(c[SCREEN][i]); al.curve[KEYS][i] = c[KEYS][i]; } al.have_curve = true;
}
static struct ends load_ends(void) {
    struct ends e = default_ends; char line_[200], k[32]; double v; FILE *f = fopen(conf_file, "re"); if (!f) return e;
    while (fgets(line_, sizeof line_, f)) {
        if (sscanf(line_, " %31[a-z_] = %lf", k, &v) != 2) continue;
#define KEY(n) if (!strcmp(k, #n)) e.n = v; else
        KEY(dark_lux) KEY(room_lux) KEY(bright_lux) KEY(keys_off_lux) KEY(dark_level) KEY(room_level) KEY(bright_level) KEY(keys_level) KEY(zero_is_dark) note("%s: %s is not known", conf_file, k);
    }
    fclose(f);
    if (e.dark_lux >= .1 && e.dark_lux < e.room_lux && e.room_lux < e.bright_lux && e.bright_lux <= 1e5 && e.dark_level >= FLOOR && e.dark_level <= e.room_level && e.room_level <= e.bright_level && e.bright_level <= al.max[SCREEN] && e.keys_level >= 0 && e.keys_level <= al.max[KEYS] && e.keys_off_lux >= 60 && e.keys_off_lux <= 1e5) return e;
    note("%s makes no sense. Using the built-in curve", conf_file); return default_ends;
}

// ---- compositor: is our screen lit, is somebody there
struct out { struct wl_output *o; uint32_t id; struct zwlr_output_power_v1 *power; };
static struct { struct wl_seat *seat; struct ext_idle_notifier_v1 *idle; struct zwlr_output_power_manager_v1 *manager; uint32_t seat_id, idle_id; struct out out[16]; struct ext_idle_notification_v1 *n[2]; bool lost; } w;
static void power_mode(void *p, struct zwlr_output_power_v1 *z, uint32_t mode) { (void)p; (void)z; al_screen(&al, mode == ZWLR_OUTPUT_POWER_V1_MODE_ON); }
static void power_failed(void *p, struct zwlr_output_power_v1 *z) { struct out *o = p; zwlr_output_power_v1_destroy(z); o->power = NULL; al_screen(&al, false); }
static const struct zwlr_output_power_v1_listener power_cb = { power_mode, power_failed };
static void ours(struct out *o) {
    if (o->power) return;
    if (!w.manager) { al_screen(&al, true); return; }
    o->power = zwlr_output_power_manager_v1_get_output_power(w.manager, o->o); zwlr_output_power_v1_add_listener(o->power, &power_cb, o);
}
static void o_geometry(void *p, struct wl_output *o, int32_t x, int32_t y, int32_t a, int32_t b, int32_t s, const char *m, const char *n, int32_t t) { (void)p; (void)o; (void)x; (void)y; (void)a; (void)b; (void)s; (void)m; (void)n; (void)t; }
static void o_mode(void *p, struct wl_output *o, uint32_t f, int32_t a, int32_t b, int32_t r) { (void)p; (void)o; (void)f; (void)a; (void)b; (void)r; }
static void o_done(void *p, struct wl_output *o) { (void)p; (void)o; }
static void o_scale(void *p, struct wl_output *o, int32_t s) { (void)p; (void)o; (void)s; }
static void o_name(void *p, struct wl_output *o, const char *n) { (void)o; if (!strcmp(n, output_name)) ours(p); }
static void o_text(void *p, struct wl_output *o, const char *n) { (void)p; (void)o; (void)n; }
static const struct wl_output_listener output_cb = { o_geometry, o_mode, o_done, o_scale, o_name, o_text };
static void idled(void *p, struct ext_idle_notification_v1 *n) { (void)n; al_idle(&al, *(const int *)p, true, now()); }
static void resumed(void *p, struct ext_idle_notification_v1 *n) { (void)n; al_idle(&al, *(const int *)p, false, now()); }
static const struct ext_idle_notification_v1_listener idle_cb = { idled, resumed };
static void global(void *p, struct wl_registry *r, uint32_t id, const char *name, uint32_t v) {
    (void)p;
    if (!w.idle && !strcmp(name, ext_idle_notifier_v1_interface.name)) { w.idle_id = id; w.idle = wl_registry_bind(r, id, &ext_idle_notifier_v1_interface, v < 2 ? v : 2); }
    else if (!w.seat && !strcmp(name, wl_seat_interface.name)) { w.seat_id = id; w.seat = wl_registry_bind(r, id, &wl_seat_interface, 1); }
    else if (!w.manager && !strcmp(name, zwlr_output_power_manager_v1_interface.name)) w.manager = wl_registry_bind(r, id, &zwlr_output_power_manager_v1_interface, 1);
    else if (!strcmp(name, wl_output_interface.name) && v >= 4) for (struct out *o = w.out; o < w.out + 16; o++) if (!o->o) { o->id = id; o->o = wl_registry_bind(r, id, &wl_output_interface, 4); wl_output_add_listener(o->o, &output_cb, o); break; }
}
static void removed(void *p, struct wl_registry *r, uint32_t id) {
    (void)p; (void)r; if (id == w.seat_id || id == w.idle_id) w.lost = true;
    for (struct out *o = w.out; o < w.out + 16; o++) if (o->o && o->id == id) { if (o->power) { zwlr_output_power_v1_destroy(o->power); al_screen(&al, false); } else if (!w.manager) al_screen(&al, false); wl_output_release(o->o); *o = (struct out){ 0 }; }
}
static const struct wl_registry_listener registry_cb = { global, removed };

// ---- logind: the lid
static bool ask_lid;
static int on_manager(sd_bus_message *m, void *p, sd_bus_error *e) { (void)m; (void)p; (void)e; ask_lid = true; return 0; }
static void read_lid(void) { int closed = 0; ask_lid = false; if (bus && sd_bus_get_property_trivial(bus, "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.login1.Manager", "LidClosed", NULL, 'b', &closed) >= 0) al_lid(&al, closed); }

static int show(void) {
    double lux = read_lux(), x = lux_x(lux);
    if (isnan(lux)) puts("light: no reading"); else printf("light: %.4g lux\n", lux);
    for (int d = 0; d < DEVS; d++) { printf("%s: %d now", d == SCREEN ? "screen" : "keys", get_level(d)); if (!isnan(lux)) printf(", the curve says %d", to_level(&al, d, curve_at(&al, d, x))); puts(""); }
    printf("curve: %s\n", al.have_curve ? curve_file : "not learned yet"); return isnan(lux);
}
int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    bool only_show = argc == 2 && !strcmp(argv[1], "--show");
    if (argc > 1 && !only_show) { puts("Usage: eyelinux-light [--show]\nMakes the screen and the keyboard light follow the room. --show prints the light and the levels and changes nothing."); return strcmp(argv[1], "--help") ? 2 : 0; }
    const char *home = getenv("HOME"), *run = getenv("XDG_RUNTIME_DIR"), *test = getenv("EYELINUX_LIGHT_ROOT"), *out = getenv("EYELINUX_LIGHT_OUTPUT"); char p[PATH_MAX];
    if (test) root = test;
    if (out) snprintf(output_name, sizeof output_name, "%s", out);
    if (!home || *home != '/' || !run || *run != '/' || strlen(home) + strlen(run) + strlen(root) > PATH_MAX - 200) { fputs("Need a user session\n", stderr); return 1; }
    snprintf(curve_file, sizeof curve_file, "%s/.local/state/eyelinux/light/curve", home); snprintf(conf_file, sizeof conf_file, "%s/.config/eyelinux-light.conf", home);
    snprintf(held_file, sizeof held_file, "%s/eyelinux-kbdlight.level", run); snprintf(awake_file, sizeof awake_file, "%s/.local/state/omarchy/indicators/stay-awake", home);
    int max[DEVS]; for (int d = 0; d < DEVS; d++) max[d] = file_number(path(p, "/sys/class/%s/%s/max_brightness", subsystem[d], device[d]));
    if (max[SCREEN] < 100) { fputs("No screen to control\n", stderr); return 1; }
    al.max[SCREEN] = max[SCREEN]; al.max[KEYS] = max[KEYS] > 0 ? max[KEYS] : 255; al.ends = default_ends; al.ends = load_ends(); al_init(&al, al.max[SCREEN], al.max[KEYS]); load_curves();
    if (only_show) return show();
    snprintf(p, sizeof p, "%s/eyelinux-light.lock", run); int lock = open(p, O_RDWR | O_CREAT | O_CLOEXEC | O_NOFOLLOW, 0600); if (lock < 0 || flock(lock, LOCK_EX | LOCK_NB)) { perror("Already running"); return 1; }
    snprintf(p, sizeof p, "%s/.local/state/eyelinux/light", home); for (char *s = p + strlen(home) + 1; *s; s++) if (*s == '/') { *s = 0; mkdir(p, 0700); *s = '/'; } mkdir(p, 0700);
    sigset_t set; sigemptyset(&set); sigaddset(&set, SIGINT); sigaddset(&set, SIGHUP); sigaddset(&set, SIGTERM); sigprocmask(SIG_BLOCK, &set, NULL); signal(SIGPIPE, SIG_IGN); int signals = signalfd(-1, &set, SFD_CLOEXEC);
    prctl(PR_SET_TIMERSLACK, 50000000UL);        // let the kernel put our wake-ups together with others
    if ((*root && !getenv("DBUS_SYSTEM_BUS_ADDRESS")) || sd_bus_open_system(&bus) < 0) { bus = NULL; note("No system bus: cannot ask logind"); }     // a test never gets the real one
    else { sd_bus_set_method_call_timeout(bus, 2000000); sd_bus_match_signal(bus, NULL, "org.freedesktop.login1", "/org/freedesktop/login1", "org.freedesktop.DBus.Properties", "PropertiesChanged", on_manager, NULL); read_lid(); }
    struct wl_display *d = wl_display_connect(NULL); if (!d) { perror("Wayland connection"); return 1; }
    struct wl_registry *r = wl_display_get_registry(d); wl_registry_add_listener(r, &registry_cb, NULL);
    if (wl_display_roundtrip(d) < 0 || !w.seat || !w.idle) { fputs("Wayland seat or idle notification unavailable\n", stderr); return 1; }
    static const int after[2] = { IDLE_KEYS, IDLE_SCREEN };
    for (int i = 0; i < 2; i++) {       // keys: input only, like eyelinux-kbdlight. Screen: a playing video counts as presence, like eyelinux-dim
        w.n[i] = !i && wl_proxy_get_version((struct wl_proxy *)w.idle) >= 2 ? ext_idle_notifier_v1_get_input_idle_notification(w.idle, after[i] * 1000, w.seat) : ext_idle_notifier_v1_get_idle_notification(w.idle, after[i] * 1000, w.seat);
        ext_idle_notification_v1_add_listener(w.n[i], &idle_cb, (void *)&after[i]);
    }
    if (wl_display_roundtrip(d) < 0 || wl_display_roundtrip(d) < 0) return 1;
    note("Following the light on %s", output_name);
    for (;;) {
        if (wl_display_dispatch_pending(d) < 0 || w.lost) break;
        if (bus) { int k; while ((k = sd_bus_process(bus, NULL)) > 0) ; if (k < 0) { note("Lost the system bus"); break; } if (ask_lid) read_lid(); }
        double next = al_step(&al, now()), wait = next - now();
        if (wl_display_flush(d) < 0 && errno != EAGAIN) break;
        struct pollfd f[3] = { { signals, POLLIN, 0 }, { wl_display_get_fd(d), POLLIN, 0 }, { bus ? sd_bus_get_fd(bus) : -1, bus ? (short)sd_bus_get_events(bus) : 0, 0 } };
        // A synchronous call may have queued a signal without leaving anything on the socket.
        if (bus) { uint64_t t; if (sd_bus_get_timeout(bus, &t) > 0 && t == 0) wait = 0; }
        if (poll(f, 3, next == NEVER && wait > 0 ? -1 : wait <= 0 ? 0 : wait > 1000 ? 1000000 : (int)ceil(wait * 1000)) < 0 && errno != EINTR) break;
        if (f[0].revents) return 0;             // levels stay as they are: always visible ones
        if (f[1].revents & (POLLERR | POLLHUP | POLLNVAL)) break;
        if ((f[1].revents & POLLIN) && wl_display_dispatch(d) < 0) break;
    }
    fputs("Lost the compositor or the bus\n", stderr); return 1;
}
