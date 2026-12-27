// SPDX-License-Identifier: MIT
// Automatic brightness: what to do, and when. No input or output of its own: light.c and the tests supply the functions below.
// Light is handled as x = log10(lux), because eyes and rooms work in ratios. The screen's level is in nits (this panel: 0 to 600).
#ifndef LIGHT_POLICY_H
#define LIGHT_POLICY_H
#include <math.h>
#include <stdbool.h>
#include <string.h>

enum { SCREEN, KEYS, DEVS };
static int get_level(int dev);              // negative on error
static int set_level(int dev, int level);   // 0 on success, after the level has been written
static double read_lux(void);               // NAN when there is no reading
static bool keys_held(void);                // eyelinux-kbdlight holds the keys dark
static bool dimmer_may_act(void);           // on battery and Stay Awake off: eyelinux-dim may dim
static void save_curves(void);
static void note(const char *format, ...) __attribute__((format(printf, 1, 2)));

enum { BINS = 61, KEEP = 64, FLOOR = 6 };   // 0.1 to 100000 lux in steps of a tenth of a decade. FLOOR: 1%, the lowest level the brightness keys give
#define X0 (-1.0)
#define DX 0.1
#define NEVER INFINITY
#define SMALL 0.12          // a change of light by a third: worth following once it has lasted
#define BIG 0.5             // threefold: follow at once
#define SLOW_WAIT 8.0
#define HAND_WAIT 2.0       // a level that has stood this long is what the owner wanted
#define STEP 0.15           // seconds between writes. The panel driver glides from one to the next over 0.25 s
#define IDLE_KEYS 25        // seconds. eyelinux-kbdlight acts after 30
#define IDLE_SCREEN 60      // eyelinux-dim acts after 90

struct ends { double dark_lux, room_lux, bright_lux, keys_off_lux; int dark_level, room_level, bright_level, keys_level, zero_is_dark; };
static const struct ends default_ends = { 0.5, 150, 10000, 200, 30, 210, 600, 105, 0 };

struct fade { bool on; double from, to, begin, secs; };
struct autolight {
    struct ends ends;
    double curve[DEVS][BINS];               // screen: ln(level). keys: level
    bool have_curve;                        // read from the owner's saved file
    int max[DEVS];
    bool lit, lid_closed, idle_keys, idle_screen;       // set by the event functions
    bool present, fresh;                    // the owner is in front of a lit screen; the next reading is the first since they are
    double quiet, keys_quiet; int found;    // after a return, others put their levels back first. The screen's level at that moment
    double ref;                             // the light that the screen's level belongs to. NAN: none yet
    bool held;                              // the owner chose an extreme level: only a big change moves it
    bool settled[DEVS], keys_due;
    int mine[DEVS];                         // last level we set or accepted. Anything else is someone else's doing
    bool hand[DEVS]; double hand_at[DEVS];
    struct fade fade[DEVS];
    double t[KEEP], x[KEEP]; int n;         // recent readings, oldest first
    double next_read, fast, next_step, planned, no_write;
    int fails, turn; double turned, patience; bool refused;
};

static double lux_x(double lux) { return lux <= 0.1 ? X0 : lux >= 1e5 ? X0 + (BINS - 1) * DX : log10(lux); }
static double line(double x, double xa, double ya, double xb, double yb) { return x <= xa ? ya : x >= xb ? yb : ya + (yb - ya) * (x - xa) / (xb - xa); }
static double base(const struct ends *e, int dev, double x) {
    if (dev == SCREEN) {                    // three points, straight between them when both scales are logarithmic
        double d = lux_x(e->dark_lux), r = lux_x(e->room_lux), b = lux_x(e->bright_lux);
        return x < r ? line(x, d, log(e->dark_level), r, log(e->room_level)) : line(x, r, log(e->room_level), b, log(e->bright_level));
    }
    double full = e->keys_level, off = lux_x(e->keys_off_lux);      // softer in the dark, dark in a bright room
    return x < 1 ? line(x, X0, .4 * full, 1, full) : line(x, off - .7, full, off, 0);
}
static void default_curves(struct autolight *a) { for (int d = 0; d < DEVS; d++) for (int i = 0; i < BINS; i++) a->curve[d][i] = base(&a->ends, d, X0 + i * DX); }
static double curve_at(const struct autolight *a, int dev, double x) {
    double p = (x - X0) / DX; int i = p <= 0 ? 0 : p >= BINS - 2 ? BINS - 2 : (int)p; double f = fmin(1, fmax(0, p - i));
    return a->curve[dev][i] * (1 - f) + a->curve[dev][i + 1] * f;
}
static double to_scale(int dev, int level) { return dev == SCREEN ? log(level < 1 ? 1 : level) : level; }
static int to_level(const struct autolight *a, int dev, double v) {
    if (dev == SCREEN) return (int)lround(fmin(a->max[SCREEN], fmax(FLOOR, exp(v))));
    return v < 8 ? 0 : (int)lround(fmin(a->max[KEYS], v));          // a faint glow is not worth its power
}
// The owner chose LEVEL in light X: pass exactly through that point, carry nearby light along, leave the rest. True if the curve could follow all the way.
static bool learn(struct autolight *a, int dev, double x, int level) {
    double *c = a->curve[dev], by = to_scale(dev, level) - curve_at(a, dev, x);
    for (int i = 0; i < BINS; i++) {
        double xi = X0 + i * DX, b = base(&a->ends, dev, xi);
        c[i] += by * line(fabs(xi - x), .15, 1, 1, 0);
        if (dev == KEYS) c[i] = fmin(a->max[KEYS], fmax(0, c[i]));
        // Never further than fourfold from the usual level. Otherwise one press to 1% in daylight would leave a black-looking screen every noon.
        else c[i] = fmin(log(a->max[SCREEN]), fmax(log(FLOOR), fmin(b + log(4), fmax(b - log(4), c[i]))));
    }
    int j = (int)fmin(BINS - 2, fmax(0, floor((x - X0) / DX)));
    if (dev == KEYS) c[j] = c[j + 1] = level;
    else {                                  // more light never means a darker screen
        for (int i = j + 1; i < BINS; i++) c[i] = fmax(c[i], c[i - 1]);
        for (int i = j - 1; i >= 0; i--) c[i] = fmin(c[i], c[i + 1]);
    }
    return abs(to_level(a, dev, curve_at(a, dev, x)) - level) <= 1 + level / 30;
}

static void al_init(struct autolight *a, int screen_max, int keys_max) {
    struct ends e = a->ends; memset(a, 0, sizeof *a); a->ends = e;
    a->max[SCREEN] = screen_max; a->max[KEYS] = keys_max; a->ref = NAN; a->patience = 1; a->mine[SCREEN] = a->mine[KEYS] = -1; a->turned = -NEVER; a->no_write = -NEVER;
    default_curves(a);
}
// Dark or away: touch nothing and read nothing. The driver stops the sensor 5 s after the last reading.
static void leave(struct autolight *a) { a->present = false; a->n = 0; for (int d = 0; d < DEVS; d++) a->fade[d].on = a->hand[d] = false; }
static void arrive(struct autolight *a, double now) {
    a->present = a->fresh = true; a->n = 0; a->fails = 0; a->patience = 1; a->fast = now + 3; a->next_read = now; a->quiet = now + .7; a->found = get_level(SCREEN);
    a->settled[SCREEN] = a->settled[KEYS] = false; a->fade[SCREEN].on = a->fade[KEYS].on = a->hand[SCREEN] = a->hand[KEYS] = false; a->keys_due = true;
}
// eyelinux-kbdlight watches for five seconds after input returns and would undo a level of 0. If the keys were dark because of us, it is not involved.
static void keys_return(struct autolight *a, double now) { a->keys_quiet = now + (a->mine[KEYS] == 0 && get_level(KEYS) == 0 && !keys_held() ? .7 : 7); a->settled[KEYS] = false; }

static void al_screen(struct autolight *a, bool lit) { a->lit = lit; }
static void al_lid(struct autolight *a, bool closed) { a->lid_closed = closed; }
static void al_idle(struct autolight *a, int seconds, bool idle, double now) {
    if (seconds == IDLE_SCREEN) a->idle_screen = idle;
    else { a->idle_keys = idle; if (idle) { a->fade[KEYS].on = a->hand[KEYS] = false; } else { keys_return(a, now); a->keys_due = true; } }
}

static double median(const double *v, int n) {
    double s[KEEP]; memcpy(s, v, n * sizeof *s);
    for (int i = 1; i < n; i++) for (int j = i; j > 0 && s[j] < s[j - 1]; j--) { double t = s[j]; s[j] = s[j - 1]; s[j - 1] = t; }
    return n % 2 ? s[n / 2] : (s[n / 2 - 1] + s[n / 2]) / 2;
}
static double recent(const struct autolight *a, double since) { int i = a->n; while (i > 0 && a->t[i - 1] >= since) i--; return i == a->n ? NAN : median(a->x + i, a->n - i); }

static void start_fade(struct autolight *a, int dev, double now, double secs) {
    int from = a->mine[dev], to = to_level(a, dev, curve_at(a, dev, a->ref));
    a->fade[dev].on = false;
    if (from < 0 || abs(to - from) <= (dev == SCREEN ? from / 50 : 3)) return;
    a->fade[dev] = (struct fade){ true, to_scale(dev, from), to_scale(dev, to), fmax(now, a->no_write), secs }; a->next_step = now;
}
enum pace { QUICK, SOON, GENTLE };
static void follow(struct autolight *a, double x, enum pace pace, double now) {
    int up = isnan(a->ref) || x > a->ref ? 1 : -1;
    if (now - a->turned > 60) a->patience = 1;                              // light that keeps going up and down is waited out longer and longer
    else if (a->turn && up != a->turn && now - a->turned < 30) a->patience = fmin(16, a->patience * 2);
    a->turn = up; a->turned = now; a->ref = x; a->held = false; a->keys_due = true;
    double by = fabs(curve_at(a, SCREEN, x) - to_scale(SCREEN, a->mine[SCREEN]));
    start_fade(a, SCREEN, now, pace == QUICK ? .6 : pace == GENTLE ? fmax(2, by / .04) : up > 0 ? fmin(1.5, fmax(.5, by / 1.2)) : fmin(3.5, fmax(.8, by / .6)));
}
static void judge(struct autolight *a, double now) {                        // a new reading has come in
    double x = a->x[a->n - 1];
    if (a->fresh || isnan(a->ref)) {
        if (a->n < 2) return;
        x = recent(a, now - 1.5); a->fresh = false;
        if (!a->have_curve) {                                               // the very first time: the present level is right for the present light
            learn(a, SCREEN, x, a->mine[SCREEN]); if (get_level(KEYS) > 0 && !keys_held()) learn(a, KEYS, x, get_level(KEYS));
            a->have_curve = true; a->ref = x; a->keys_due = true; save_curves(); note("Starting from level %d at %.3g lux", a->mine[SCREEN], pow(10, x)); return;
        }
        if (isnan(a->ref) || fabs(x - a->ref) >= SMALL) follow(a, x, QUICK, now);
        return;
    }
    double by = x - a->ref; int i;
    if (fabs(by) >= BIG) a->fast = now + 2;                                 // look closer: four readings a second
    double wait = (by > 0 ? .5 : 1) * a->patience;                          // a hand in front of the sensor is short
    for (i = a->n; i > 0 && (a->x[i - 1] - a->ref) * (by > 0 ? 1 : -1) >= BIG - .1; i--) ;
    if (fabs(by) >= BIG && a->n - i >= 3 && now - a->t[i] >= wait - 1e-6) { follow(a, recent(a, now - fmin(wait, 2)), SOON, now); return; }
    if (a->held || fabs(by) < SMALL) return;
    for (i = a->n; i > 0 && (a->x[i - 1] - a->ref) * (by > 0 ? 1 : -1) >= SMALL; i--) ;
    if (i < a->n && now - a->t[i] >= SLOW_WAIT * fmin(4, a->patience) - 1e-6) follow(a, recent(a, now - SLOW_WAIT), GENTLE, now);
}
static void take_reading(struct autolight *a, double now) {
    double lux = read_lux(), last = a->n ? a->x[a->n - 1] : NAN;
    // A dark room still gives a little light, a dead sensor gives exactly nothing. Believe 0 only if it was dark already.
    if (!(lux >= 0 && lux < 2e5) || (lux == 0 && !a->ends.zero_is_dark && !(last < log10(5)))) {
        static const int again[] = { 1, 2, 5, 10, 30, 60 };
        if (++a->fails == 3) note("No reading from the light sensor. Leaving the levels alone and trying again now and then");
        a->next_read = now + again[a->fails > 6 ? 5 : a->fails - 1]; if (a->fails >= 3) a->n = 0; return;
    }
    if (a->fails >= 3) { note("The light sensor is back"); a->fresh = true; a->fast = now + 2; }
    a->fails = 0;
    if (a->n == KEEP) { memmove(a->t, a->t + 1, (KEEP - 1) * sizeof *a->t); memmove(a->x, a->x + 1, (KEEP - 1) * sizeof *a->x); a->n--; }
    a->t[a->n] = now; a->x[a->n++] = lux_x(lux);
    if (now >= a->quiet && !a->hand[SCREEN] && a->settled[SCREEN]) judge(a, now);
    a->next_read = now + (a->fast > now || a->fresh ? .25 : 1);
}
// Has somebody else changed the level? While the owner is there it was the owner: stop, and learn it once it has stood for two seconds.
static void watch(struct autolight *a, int dev, double now) {
    int is = get_level(dev);
    if (is < 0) return;
    if (!a->settled[dev]) {
        a->settled[dev] = true;
        int was = a->mine[dev]; a->mine[dev] = is;
        if (dev == KEYS || was < 0 || is == was) return;
        if (was > 90 && is == (was / 2 < 90 ? 90 : was / 2)) { note("The screen was left dimmed at %d", is); a->ref = NAN; return; }
        if (is == a->found) { a->held = true; return; }                     // changed while nobody was there: leave it, learn nothing
    } else if (is == a->mine[dev]) {
        if (!a->hand[dev] || now - a->hand_at[dev] < HAND_WAIT) return;
        a->hand[dev] = false; double x = recent(a, now - 3);
        if (isnan(x)) return;                                               // without a reading there is nothing to learn, and nothing that would change the level either
        bool all = learn(a, dev, x, is); a->have_curve = true; if (dev == SCREEN) { a->ref = x; a->held = !all; } else a->keys_due = false;
        note("%s: level %d at %.3g lux, remembered", dev == SCREEN ? "Screen" : "Keys", is, pow(10, x)); save_curves(); return;
    }
    a->mine[dev] = is; a->fade[dev].on = false; if (dev == KEYS) a->keys_due = false;
    if (a->idle_screen) { a->held = dev == SCREEN ? true : a->held; return; }       // nobody is there, so another program did it: leave it, learn nothing
    a->hand[dev] = true; a->hand_at[dev] = now;
}
static void advance(struct autolight *a, int dev, double now) {
    struct fade *f = &a->fade[dev]; double p = fmin(1, (now + STEP - f->begin) / f->secs); int level = to_level(a, dev, f->from + (f->to - f->from) * p * p * (3 - 2 * p));
    if (p >= 1) f->on = false;
    if (level == a->mine[dev]) return;
    if (set_level(dev, level)) {                                            // for example while another console is in front
        if (!a->refused) note("Cannot set the %s level. Trying again once a minute", dev == SCREEN ? "screen" : "keyboard");
        a->refused = true; a->no_write = f->begin = now + 60; f->from = to_scale(dev, a->mine[dev]); f->on = true; return;
    }
    a->refused = false;
    int is = get_level(dev); a->mine[dev] = is > level && level < 30 ? is : level;  // a panel may refuse very low levels
}

// Does what is due and returns when to be called again. Call it after every event too.
static double al_step(struct autolight *a, double now) {
    bool here = a->lit && !a->lid_closed && !(a->idle_screen && dimmer_may_act());
    if (!here) { if (a->present) leave(a); return a->planned = NEVER; }
    if (!a->present || (a->planned < NEVER && now - a->planned > 10)) { if (!a->idle_keys) keys_return(a, now); arrive(a, now); }      // also after the machine or this program stood still
    if (now >= a->quiet) watch(a, SCREEN, now);
    bool keys = !a->idle_keys && now >= a->quiet && now >= a->keys_quiet && get_level(KEYS) >= 0;
    if (keys && get_level(KEYS) != a->mine[KEYS] && keys_held()) keys = false;
    if (keys) watch(a, KEYS, now);
    if (now >= a->next_read) take_reading(a, now);
    bool write = now >= a->no_write;
    if (write && keys && a->keys_due && !a->hand[KEYS] && !a->fresh && !isnan(a->ref)) { a->keys_due = false; start_fade(a, KEYS, now, 1); }
    if (now >= a->next_step - 1e-6) {
        a->next_step = write ? NEVER : a->no_write;
        for (int d = 0; d < DEVS; d++) if (a->fade[d].on && now >= a->no_write && (d == SCREEN || keys)) { advance(a, d, now); if (a->fade[d].on) a->next_step = now + STEP; }
    }
    double next = a->next_read;
    if (now < a->quiet) next = fmin(next, a->quiet);
    if (a->keys_due && !a->idle_keys && now < a->keys_quiet) next = fmin(next, a->keys_quiet);
    for (int d = 0; d < DEVS; d++) if (a->hand[d]) next = fmin(next, fmax(now + .05, a->hand_at[d] + HAND_WAIT));
    if (a->fade[SCREEN].on || a->fade[KEYS].on) next = fmin(next, fmax(now + .01, a->next_step));
    return a->planned = next;
}
#endif
