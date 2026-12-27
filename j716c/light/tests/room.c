// A make-believe compositor for the tests: one line per command on stdin.
//   out NAME | gone NAME | lit NAME 0|1 | idle SECONDS 0|1
// Prints when the program under test binds something that changes colours, which it never should.
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wayland-server.h>
#include "idle-server.h"
#include "power-server.h"
static struct wl_display *d;
static struct o { char name[16]; struct wl_global *g; int lit; struct wl_resource *power; } outs[4];
static struct { int secs; struct wl_resource *r; } idles[8];
static void destroy(struct wl_client *c, struct wl_resource *r) { (void)c; wl_resource_destroy(r); }
static const struct wl_output_interface out_i = { destroy };
static void out_bind(struct wl_client *c, void *p, uint32_t v, uint32_t id) { struct o *o = p; struct wl_resource *r = wl_resource_create(c, &wl_output_interface, v, id); wl_resource_set_implementation(r, &out_i, o, NULL); wl_output_send_name(r, o->name); wl_output_send_done(r); }
static void seat_bind(struct wl_client *c, void *p, uint32_t v, uint32_t id) { (void)p; wl_resource_set_implementation(wl_resource_create(c, &wl_seat_interface, v, id), NULL, NULL, NULL); }
static const struct ext_idle_notification_v1_interface note_i = { destroy };
static void idle_get(struct wl_client *c, struct wl_resource *r, uint32_t id, uint32_t ms, struct wl_resource *seat) { (void)seat; for (int i = 0; i < 8; i++) if (!idles[i].secs) { idles[i].secs = ms / 1000; idles[i].r = wl_resource_create(c, &ext_idle_notification_v1_interface, wl_resource_get_version(r), id); wl_resource_set_implementation(idles[i].r, &note_i, NULL, NULL); printf("asked idle %u\n", ms / 1000); return; } }
static const struct ext_idle_notifier_v1_interface idle_i = { destroy, idle_get, idle_get };
static void idle_bind(struct wl_client *c, void *p, uint32_t v, uint32_t id) { (void)p; memset(idles, 0, sizeof idles); wl_resource_set_implementation(wl_resource_create(c, &ext_idle_notifier_v1_interface, v, id), &idle_i, NULL, NULL); }
static void set_mode(struct wl_client *c, struct wl_resource *r, uint32_t m) { (void)c; (void)r; printf("SWITCHED THE SCREEN %u\n", m); }
static const struct zwlr_output_power_v1_interface pow_i = { set_mode, destroy };
static void pow_gone(struct wl_resource *r) { for (int i = 0; i < 4; i++) if (outs[i].power == r) outs[i].power = NULL; }
static void pow_get(struct wl_client *c, struct wl_resource *m, uint32_t id, struct wl_resource *out) { (void)m; struct o *o = wl_resource_get_user_data(out); o->power = wl_resource_create(c, &zwlr_output_power_v1_interface, 1, id); wl_resource_set_implementation(o->power, &pow_i, o, pow_gone); zwlr_output_power_v1_send_mode(o->power, o->lit); }
static const struct zwlr_output_power_manager_v1_interface man_i = { pow_get, destroy };
static void man_bind(struct wl_client *c, void *p, uint32_t v, uint32_t id) { (void)p; wl_resource_set_implementation(wl_resource_create(c, &zwlr_output_power_manager_v1_interface, v, id), &man_i, NULL, NULL); }
static const struct wl_interface ctm = { "hyprland_ctm_control_manager_v1", 1, 0, NULL, 0, NULL }, gam = { "zwlr_gamma_control_manager_v1", 1, 0, NULL, 0, NULL };
static void colour(struct wl_client *c, void *p, uint32_t v, uint32_t id) { printf("BOUND %s\n", ((const struct wl_interface *)p)->name); wl_resource_create(c, p, v, id); }
static int command(int fd, uint32_t mask, void *p) {
    char l[100], n[16]; int a, b; (void)fd; (void)mask; (void)p;
    if (!fgets(l, sizeof l, stdin)) { wl_display_terminate(d); return 0; }
    if (sscanf(l, "out %15s", n) == 1) { for (int i = 0; i < 4; i++) if (!outs[i].g) { strcpy(outs[i].name, n); outs[i].lit = 1; outs[i].g = wl_global_create(d, &wl_output_interface, 4, &outs[i], out_bind); break; } }
    else if (sscanf(l, "gone %15s", n) == 1) { for (int i = 0; i < 4; i++) if (outs[i].g && !strcmp(outs[i].name, n)) { wl_global_destroy(outs[i].g); outs[i].g = NULL; if (outs[i].power) zwlr_output_power_v1_send_failed(outs[i].power); } }
    else if (sscanf(l, "lit %15s %d", n, &a) == 2) { for (int i = 0; i < 4; i++) if (outs[i].g && !strcmp(outs[i].name, n)) { outs[i].lit = a; if (outs[i].power) zwlr_output_power_v1_send_mode(outs[i].power, a); } }
    else if (sscanf(l, "idle %d %d", &a, &b) == 2) { for (int i = 0; i < 8; i++) if (idles[i].secs == a) { if (b) ext_idle_notification_v1_send_idled(idles[i].r); else ext_idle_notification_v1_send_resumed(idles[i].r); } }
    return 0;
}
int main(void) {
    setvbuf(stdout, NULL, _IOLBF, 0); setvbuf(stdin, NULL, _IONBF, 0); d = wl_display_create(); const char *s = wl_display_add_socket_auto(d); if (!s) return 1;
    wl_global_create(d, &wl_seat_interface, 1, NULL, seat_bind); wl_global_create(d, &ext_idle_notifier_v1_interface, 2, NULL, idle_bind); wl_global_create(d, &zwlr_output_power_manager_v1_interface, 1, NULL, man_bind);
    wl_global_create(d, &ctm, 1, (void *)&ctm, colour); wl_global_create(d, &gam, 1, (void *)&gam, colour);
    wl_event_loop_add_fd(wl_display_get_event_loop(d), 0, WL_EVENT_READABLE, command, NULL); printf("%s\n", s); wl_display_run(d); return 0;
}
