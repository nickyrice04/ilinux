/* Test client for a private headless Hyprland: makes a virtual keyboard, then on each line of stdin
 * takes an input-method keyboard grab (what fcitx5 does when a text field gets focus) and reports
 * the keymap file it receives. */
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include <wayland-client.h>
#include <xkbcommon/xkbcommon.h>
#include "proto.h"
static struct wl_seat *seat; static struct zwp_virtual_keyboard_manager_v1 *vm; static struct zwp_input_method_manager_v2 *im; static int got;
static void look(const char *who, int fd, uint32_t size) {
  struct stat s; fstat(fd, &s); char p[64], l[128] = ""; snprintf(p, sizeof p, "/proc/self/fd/%d", fd); ssize_t n = readlink(p, l, sizeof l - 1); if (n > 0) l[n] = 0;
  for (char *c = l; *c; c++) if (*c == '-' && c > l + 12) { strcpy(c, "..."); break; }
  char *m = mmap(0, size, PROT_READ, MAP_PRIVATE, fd, 0); int ok = 0;
  if (m != MAP_FAILED) { struct xkb_context *x = xkb_context_new(0); struct xkb_keymap *k = m[size-1] ? 0 : xkb_keymap_new_from_string(x, m, XKB_KEYMAP_FORMAT_TEXT_V1, 0); ok = k != 0; }
  int w = open(p, O_RDWR); printf("{\"%s\":\"keymap\",\"size\":%u,\"file_size\":%ld,\"parses\":%d,\"reopen_rw\":%d,\"file\":\"%s\"}\n", who, size, (long)s.st_size, ok, w >= 0, l); if (w >= 0) close(w); close(fd); got = 1;
}
static void g_map(void *d, struct zwp_input_method_keyboard_grab_v2 *g, uint32_t f, int32_t fd, uint32_t s) { (void)d; (void)g; (void)f; look("grab", fd, s); }
static void g_key(void *d, struct zwp_input_method_keyboard_grab_v2 *g, uint32_t a, uint32_t b, uint32_t c, uint32_t e) { (void)d;(void)g;(void)a;(void)b;(void)c;(void)e; }
static void g_mod(void *d, struct zwp_input_method_keyboard_grab_v2 *g, uint32_t a, uint32_t b, uint32_t c, uint32_t e, uint32_t h) { (void)d;(void)g;(void)a;(void)b;(void)c;(void)e;(void)h; }
static void g_rep(void *d, struct zwp_input_method_keyboard_grab_v2 *g, int32_t a, int32_t b) { (void)d;(void)g;(void)a;(void)b; }
static const struct zwp_input_method_keyboard_grab_v2_listener GL = {g_map, g_key, g_mod, g_rep};
static void k_map(void *d, struct wl_keyboard *k, uint32_t f, int32_t fd, uint32_t s) { (void)d;(void)k;(void)f; look("wl_keyboard", fd, s); }
static void k_ent(void *d, struct wl_keyboard *k, uint32_t s, struct wl_surface *u, struct wl_array *a) { (void)d;(void)k;(void)s;(void)u;(void)a; }
static void k_lea(void *d, struct wl_keyboard *k, uint32_t s, struct wl_surface *u) { (void)d;(void)k;(void)s;(void)u; }
static void k_key(void *d, struct wl_keyboard *k, uint32_t a, uint32_t b, uint32_t c, uint32_t e) { (void)d;(void)k;(void)a;(void)b;(void)c;(void)e; }
static void k_mod(void *d, struct wl_keyboard *k, uint32_t a, uint32_t b, uint32_t c, uint32_t e, uint32_t h) { (void)d;(void)k;(void)a;(void)b;(void)c;(void)e;(void)h; }
static void k_rep(void *d, struct wl_keyboard *k, int32_t a, int32_t b) { (void)d;(void)k;(void)a;(void)b; }
static const struct wl_keyboard_listener KL = {k_map, k_ent, k_lea, k_key, k_mod, k_rep};
static void add(void *d, struct wl_registry *r, uint32_t n, const char *i, uint32_t v) { (void)d;(void)v;
  if (!strcmp(i, "wl_seat")) seat = wl_registry_bind(r, n, &wl_seat_interface, 4);
  if (!strcmp(i, "zwp_virtual_keyboard_manager_v1")) vm = wl_registry_bind(r, n, &zwp_virtual_keyboard_manager_v1_interface, 1);
  if (!strcmp(i, "zwp_input_method_manager_v2")) im = wl_registry_bind(r, n, &zwp_input_method_manager_v2_interface, 1); }
static void del(void *d, struct wl_registry *r, uint32_t n) { (void)d;(void)r;(void)n; }
static const struct wl_registry_listener RL = {add, del};
int main(void) {
  setvbuf(stdout, 0, _IOLBF, 0); struct wl_display *w = wl_display_connect(0); if (!w) { puts("{\"client\":\"no display\"}"); return 1; }
  wl_registry_add_listener(wl_display_get_registry(w), &RL, 0); wl_display_roundtrip(w); if (!seat || !vm || !im) { puts("{\"client\":\"protocols missing\"}"); return 1; }
  struct xkb_context *x = xkb_context_new(0); struct xkb_keymap *k = xkb_keymap_new_from_names(x, 0, 0); char *s = xkb_keymap_get_as_string(k, XKB_KEYMAP_FORMAT_TEXT_V1); size_t n = strlen(s) + 1;
  int fd = memfd_create("client-keymap", MFD_CLOEXEC); if (write(fd, s, n) != (ssize_t)n) return 1;
  struct zwp_virtual_keyboard_v1 *v = zwp_virtual_keyboard_manager_v1_create_virtual_keyboard(vm, seat); zwp_virtual_keyboard_v1_keymap(v, 1, fd, n); zwp_virtual_keyboard_v1_key(v, 1, 30, 1); zwp_virtual_keyboard_v1_key(v, 2, 30, 0); wl_display_roundtrip(w);
  wl_keyboard_add_listener(wl_seat_get_keyboard(seat), &KL, 0); wl_display_roundtrip(w); wl_display_roundtrip(w); puts("{\"client\":\"ready\"}");
  struct zwp_input_method_v2 *m = zwp_input_method_manager_v2_get_input_method(im, seat); char line[16];
  while (fgets(line, sizeof line, stdin)) { got = 0; struct zwp_input_method_keyboard_grab_v2 *g = zwp_input_method_v2_grab_keyboard(m); zwp_input_method_keyboard_grab_v2_add_listener(g, &GL, 0);
    int r = wl_display_roundtrip(w); if (r >= 0) r = wl_display_roundtrip(w); if (r < 0) { puts("{\"client\":\"compositor connection lost\"}"); return 9; } if (!got) puts("{\"grab\":\"no keymap\"}"); zwp_input_method_keyboard_grab_v2_release(g); wl_display_roundtrip(w); }
  return 0;
}
