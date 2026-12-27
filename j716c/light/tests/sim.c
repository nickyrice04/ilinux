// The decisions of ../policy.h in a made-up room, in made-up time. The other programs are not imitated: this compiles the rules that the installed
// eyelinux-dim (dim/policy.h) and eyelinux-kbdlight (idle/kbdlight/policy.h) run, and Omarchy's steps for the keys and the lock.
#include <math.h>
#include <stdarg.h>
#include <stdio.h>
#include <stdlib.h>
#include "../policy.h"
#include "../../../../dim/policy.h"
#include "../../idle/kbdlight/policy.h"

// ---- the world
static double T, ambient = 150, noise = .02, glow = .004, sensor_x; static int panel = 210, keys = 105, record_, panel_floor;
static enum { FINE, ERROR_, ZERO, GARBAGE, FROZEN } sensor; static double frozen; static bool ac = true, awake_mark, refuse, quiet_log = true;
static int writes[DEVS], tried, reads, saves, turns, black; static double first_write, path_; static int last_dir; static char logged[4096];
static double (*room)(double);
static double rnd(void) { return rand() / (RAND_MAX + 1.0); }
static int get_level(int d) { return d == SCREEN ? panel : keys; }
static int set_level(int d, int l) {
    tried++; if (refuse) return -1;
    if (!writes[d] || (d == SCREEN && isnan(first_write))) { if (d == SCREEN) first_write = T; }
    writes[d]++;
    if (d == SCREEN) { int dir = l > panel ? 1 : -1; if (last_dir && dir != last_dir) turns++; last_dir = dir; path_ += fabs(log((double)l / panel)); if (l < 6) black++; panel = l < panel_floor ? panel_floor : l; } else keys = l;
    return 0;
}
static double light(void) { double l = room ? room(T) : ambient; return (l + glow * panel) * exp(noise * (rnd() + rnd() + rnd() - 1.5) * 2); }
static double read_lux(void) {
    static const double junk[] = { -5, 1e9, 3e5 }; reads++;
    switch (sensor) { case ERROR_: return NAN; case ZERO: return 0; case GARBAGE: return junk[reads % 3]; case FROZEN: return frozen; default: return light(); }
}
static bool keys_held(void) { return record_ > 0; }
static bool dimmer_may_act(void) { return !ac && !awake_mark; }
static struct autolight a; static double saved[DEVS][BINS]; static bool have_saved;
static void save_curves(void) { saves++; memcpy(saved, a.curve, sizeof saved); have_saved = true; }
static void note(const char *f, ...) { va_list v; va_start(v, f); char b[300]; vsnprintf(b, sizeof b, f, v); va_end(v); if (!quiet_log) printf("      %8.2f %s\n", T, b); strncat(logged, b, sizeof logged - strlen(logged) - 1); }
// what eyelinux-dim and eyelinux-kbdlight need
static int current(void) { return panel; }
static int brightness(int l) { if (l >= 0) panel = l; return l >= 0 ? 0 : panel; }
static bool battery(void) { return !ac; }
static bool stay_awake(void) { return awake_mark; }
static int level_get(void) { return keys; }
static int level_set(int l) { keys = l; return 0; }
static void remember(int l) { record_ = l > 0 ? l : 0; }
static struct policy dimmer = { .apply = true }; static struct light kbd = { .apply = true };

// ---- time and people
static double input_at, next, dim_poll, kbd_poll, kbd_late, restore_at; static bool idle25, idle30, idle60, idle90, running = true, lit = true;
static void call(void) { if (running) next = al_step(&a, T); }
static void touch(void) {           // any key or the trackpad. The compositor tells every program at once
    input_at = T;
    if (idle90) { idle90 = false; restore_at = T + .02; } if (idle30) { idle30 = false; light_on(&kbd); }
    if (idle60) { idle60 = false; al_idle(&a, IDLE_SCREEN, false, T); } if (idle25) { idle25 = false; al_idle(&a, IDLE_KEYS, false, T); }
    call();
}
static bool typing;
static void run(double secs) {
    for (double end = T + secs; T < end - 1e-9; T += .01) {
        if (typing && T - input_at > 3) touch();
        double i = T - input_at;
        if (i >= 25 && !idle25) { idle25 = true; al_idle(&a, IDLE_KEYS, true, T); call(); }
        if (i >= 30 && !idle30) { idle30 = true; light_off(&kbd); }
        if (i >= 60 && !idle60) { idle60 = true; al_idle(&a, IDLE_SCREEN, true, T); call(); }
        if (i >= 90 && !idle90) { idle90 = true; dim(&dimmer); }
        if (restore_at && T >= restore_at) { restore_at = 0; restore(&dimmer); }
        if (idle90 && dimmer.target && T >= dim_poll) { check_level(&dimmer); dim_poll = T + 1; }
        if (kbd.recheck && T >= kbd_poll) { light_check(&kbd); kbd_poll = T + 1; } else if (!kbd.recheck) kbd_poll = T + 1 + kbd_late;
        if (running && T >= next - 1e-9) call();
    }
}
static void screen(bool on) { lit = on; al_screen(&a, on); call(); }
static void lid(bool closed) { al_lid(&a, closed); call(); }
static void press(int step) {       // BrightnessModel.js: 5% steps, 1% at the bottom, between 1% and 100%
    int c = (int)lround(panel / 6.0), t = step > 0 ? (c < 5 ? c + 1 : c + 5) : (c <= 5 ? c - 1 : c - 5); t = t > 100 ? 100 : t < 1 ? 1 : t; panel = t * 6; touch();
}
static void press_keys(int step) { keys += step * 25; if (keys > 255) keys = 255; if (keys < 0) keys = 0; touch(); }
static int blanked;
static void lock_blank(void) { blanked = keys; keys = 0; screen(false); }       // omarchy-brightness-keyboard off (saves the level), then the screen
static void lock_wake(void) { touch(); keys = blanked; screen(true); }
static void start(void) { struct ends e = default_ends; if (!a.ends.dark_level) a.ends = e; al_init(&a, 600, 255); if (have_saved) { memcpy(a.curve, saved, sizeof saved); a.have_curve = true; } running = true; next = T; al_screen(&a, lit); }
static void fresh_world(double lux) {
    memset(&a, 0, sizeof a); ambient = lux; room = NULL; noise = .02; panel = 210; keys = 105; record_ = 0; panel_floor = 0; sensor = FINE; ac = true; awake_mark = refuse = false; have_saved = false;
    memset(&dimmer, 0, sizeof dimmer); dimmer.apply = true; memset(&kbd, 0, sizeof kbd); kbd.apply = true; T += 1000; input_at = T; idle25 = idle30 = idle60 = idle90 = false; typing = true; lit = true; restore_at = 0;
    dim_poll = kbd_poll = 0; logged[0] = 0; start(); (void)sensor_x;
}
static void count(void) { writes[0] = writes[1] = tried = reads = saves = turns = black = last_dir = 0; path_ = 0; first_write = NAN; }

// ---- checks
static int bad, done;
static void ok(bool good, const char *f, ...) { va_list v; va_start(v, f); printf(good ? "ok    " : "FAIL  "); vprintf(f, v); puts(""); va_end(v); done++; if (!good) bad++; }
static bool near_(int x, int y, int by) { return abs(x - y) <= by; }

static void curves(void) {
    int wrong = 0, inexact = 0, clamped = 0;
    for (int r = 0; r < 20000; r++) {
        if (r % 20 == 0) { memset(&a, 0, sizeof a); a.ends = default_ends; al_init(&a, 600, 255); }
        double x = -1 + 6 * rnd(); int l = 6 + rand() % 595, k = rand() % 256; bool all = learn(&a, SCREEN, x, l); learn(&a, KEYS, x, k);
        if (all ? !near_(to_level(&a, SCREEN, curve_at(&a, SCREEN, x)), l, 1 + l / 30) : 0) inexact++;
        if (!all) clamped++;
        int kk = to_level(&a, KEYS, curve_at(&a, KEYS, x)); if (!near_(kk, k < 8 ? 0 : k, 1)) inexact++;
        int before = 0;
        for (int i = 0; i <= 600; i++) { int s = to_level(&a, SCREEN, curve_at(&a, SCREEN, -1 + i * .01)), q = to_level(&a, KEYS, curve_at(&a, KEYS, -1 + i * .01)); if (s < before || s < FLOOR || s > 600 || q < 0 || q > 255) wrong++; before = s; }
    }
    ok(!wrong && !inexact, "20000 random choices by the owner: the curve passes through each, more light is never darker, always 6 to 600 (%d wrong, %d missed, %d beyond the fourfold limit)", wrong, inexact, clamped);
}
static double later(double t) { return t; }
static double t0_, from_, to_, room_ratio;
static double pulse(double t) { return from_ * (fmod(t - t0_, to_) < to_ / 2 ? 1 : room_ratio); }
static double sunset(double t) { return 1000 * pow(.05, fmin(1, fmax(0, (t - t0_) / 1800))); }
static double tv(double t) { double s = floor((t - t0_) / 1.7); srand((unsigned)s); double v = 2 * exp(1.6 * (rnd() - .4)); return v; }
static double clouds(double t) { return 3000 * exp(.9 * sin((t - t0_) * 2 * M_PI / 25)); }
static double lamps(double t) { return fmod(t - t0_, 4) < 2 ? 5 : 60; }
static double wave(double t) { double p = fmod(t - t0_, 10); return p > 0 && p < .8 ? 8 : 300; }

int main(int argc, char **argv) {
    quiet_log = argc < 2; (void)argv; (void)later; setvbuf(stdout, NULL, _IOLBF, 0);
    FILE *null = NULL; (void)null; curves();

    fresh_world(150); count(); run(60); ok(!writes[0] && !writes[1] && panel == 210 && keys == 105 && saves == 1, "first start: nothing moves, 210 becomes right for this room");

    for (int dir = 0; dir < 2; dir++) {
        double worst = 0, end = 0; srand(1);
        for (int i = 0; i < 40; i++) { fresh_world(150); run(20 + rnd()); count(); t0_ = T; ambient = dir ? 4 : 3000; int goal = 0; run(12); goal = panel; (void)goal; worst = fmax(worst, first_write - t0_);
            fresh_world(150); run(20 + rnd()); t0_ = T; ambient = dir ? 4 : 3000; int was = panel; while (T < t0_ + 12 && fabs(log((double)panel / was)) < .9 * fabs(log((double)goal / was))) run(.01); end = fmax(end, T - t0_); }
        ok(worst <= 2.2 && end < 6, "light %s: starts after at most %.1f s, nine tenths done after %.1f s (40 tries), ends at %d", dir ? "off (150 to 4 lux)" : "on (150 to 3000 lux)", worst, end, panel);
    }
    fresh_world(1000); run(30); count(); t0_ = T; room = sunset; int before = panel, biggest = 0, l = panel; for (int i = 0; i < 1900 * 7; i++) { run(1 / 7.); biggest = (int)fmax(biggest, 1000 * fabs(log((double)panel / l))); l = panel; }
    ok(turns == 0 && biggest <= 45 && panel < before, "sunset in 30 minutes: %d to %d, always downwards, largest step %.1f%%, %d writes", before, panel, biggest / 10., writes[0]);
    struct { const char *name; double (*f)(double); double lux, minutes; int most; } r[] = { { "television in a dark room", tv, 2, 30, 6 }, { "clouds every 25 s", clouds, 3000, 30, 8 }, { "driving under street lamps", lamps, 20, 30, 6 }, { "a hand waving over the sensor", wave, 300, 30, 0 } };
    for (int i = 0; i < 4; i++) { fresh_world(r[i].lux); room = r[i].f; t0_ = T; run(20); count(); run(r[i].minutes * 60); ok(turns <= r[i].most, "%s, %.0f minutes: the screen changed direction %d times, %d writes", r[i].name, r[i].minutes, turns, writes[0]); }
    int most = 0; double at_p = 0, at_r = 0;
    for (double p = 1; p < 60; p *= 1.12) for (room_ratio = 1.4; room_ratio < 200; room_ratio *= 1.9) { fresh_world(20); from_ = 20; to_ = p; t0_ = T; room = pulse; run(20); count(); run(1800); if (turns > most) { most = turns; at_p = p; at_r = room_ratio; } }
    ok(most <= 40, "light switching between two levels, 252 mixtures of period (1 to 60 s) and strength (1.4 to 200 times), 30 minutes each: at most %d changes of direction (every %.0f s, %.0f times)", most, at_p, at_r);
    room = NULL; int worst_turns = 0; for (int g = 0; g < 6; g++) { fresh_world(.3); glow = .02 * g; noise = .05; run(30); ambient = 40; run(20); ambient = .3; run(20); count(); run(600); if (turns > worst_turns) worst_turns = turns; } glow = .004;
    ok(worst_turns <= 1, "the screen lighting up its own sensor (up to 0.1 lux per level): it settles, %d changes of direction in 10 minutes", worst_turns);

    fresh_world(150); run(20); count(); press(1); run(.2); press(1); run(.2); press(1); int chosen = panel; run(120);
    ok(panel == chosen && !writes[0] && saves == 1, "brightness key pressed three times: stays at %d, learned once, not one write against it", chosen);
    ambient = 4; run(30); int dark = panel; ambient = 150; run(30); ok(near_(panel, chosen, 10) && dark < chosen, "into the dark (%d) and back: %d again", dark, panel);
    running = false; run(5); panel = 100; start(); run(20); ok(near_(panel, chosen, 10), "killed, level changed meanwhile, started again: %d, remembered", panel);
    fresh_world(150); run(20); ambient = 3000; run(1.6); press(-1); int c2 = panel; count(); run(60); ok(panel == c2 && !writes[0], "a key pressed in the middle of a fade stops it at %d", c2);
    fresh_world(500); run(20); for (int i = 0; i < 20; i++) { press(-1); run(.1); } count(); double drift = 500; for (int i = 0; i < 60; i++) { ambient = drift * (1 + i * .02); run(10); } int low = panel, w = writes[0]; ambient = 4; run(20); ambient = 700; run(20);
    ok(low == 6 && !w && panel > 60, "turned down to 1%% in daylight: stays there while the light drifts; after a dark room it comes back at %d, not black", panel);

    // eyelinux-dim, with its own rules
    fresh_world(150); ac = false; run(20); typing = false; run(85); count(); run(100); bool dimmed = panel == 105; int rd = reads; ambient = 170; run(200); int w0 = writes[0]; touch(); typing = true; run(10);
    ok(dimmed && !w0 && !rd && near_(panel, 210, 8), "eyelinux-dim: dims to 105 on battery, no write and no reading while dimmed, back at %d on touch", panel);
    fresh_world(150); ac = false; run(20); typing = false; run(120); ambient = 4; run(60); touch(); typing = true; run(10); ok(dimmer.target == 0 && panel < 150 && panel >= 6 && panel != 105, "the room went dark while dimmed: %d a few seconds after touch", panel);
    fresh_world(150); ac = false; run(20); typing = false; run(120); dimmer.target = 0; touch(); typing = true; run(10); ok(near_(panel, 210, 8) && strstr(logged, "left dimmed"), "eyelinux-dim killed while dimmed: the screen does not stay dark, %d", panel);
    fresh_world(150); ac = false; run(20); typing = false; run(120); press(1); int c3 = panel; typing = true; run(30); ok(panel == c3 || near_(panel, 210, 8), "woken from dim with the brightness key: %d, and it stays", panel);
    fresh_world(150); ac = true; run(20); typing = false; run(300); count(); ambient = 3000; run(20); ok(writes[0] && panel > 300, "reading without touching anything on the charger: still follows the room, %d", panel);
    fresh_world(150); ac = false; awake_mark = true; run(20); typing = false; run(300); count(); ambient = 3000; run(20); ok(writes[0] && panel > 300, "the same on battery with Stay Awake on: %d", panel);
    fresh_world(150); run(20); typing = false; run(100); panel = 50; count(); run(300); ok(panel == 50 && !writes[0] && !saves, "another program changes the level while nobody is there: left alone, nothing learned");

    // eyelinux-kbdlight, with its own rules
    fresh_world(20); run(20); int klit = keys; typing = false; run(40); count(); bool held = keys == 0 && record_; ambient = 3; run(60); int kw = writes[1]; touch(); int back = keys; typing = true; run(20);
    ok(held && !kw && back == klit && keys > 0, "eyelinux-kbdlight: dark after 30 s, never lit by us meanwhile, back at %d at once, then %d for the darker room", back, keys);
    fresh_world(20); run(20); ambient = 2000; run(20); bool off = keys == 0; typing = false; run(60); touch(); typing = true; count(); run(30); ok(off && keys == 0 && !writes[1] && !record_, "bright room: keys off, and they stay off after a pause");
    typing = false; run(60); ambient = 5; run(60); int still = keys; touch(); typing = true; run(2.5); ok(!still && keys > 60, "it got dark meanwhile: keys stay dark until touched, then light within 2.5 s (%d)", keys);
    int lost = 0, kmost = 0; for (int i = 0; i < 40; i++) { fresh_world(20); kbd_late = i * .05; run(20); typing = false; run(45); ambient = 2000; touch(); typing = true; count(); run(30); lost += keys != 0 || kbd.recheck; kmost = (int)fmax(kmost, writes[1]); } kbd_late = 0;
    ok(!lost && kmost <= 9, "bright after a pause: keys off for good, no tug of war with the unlock check, however that is timed (40 tries, at most %d writes)", kmost);
    fresh_world(20); run(20); typing = false; run(40); running = false; ambient = 3; run(5); start(); count(); run(20); ok(!writes[1] && !keys && record_ == klit, "started while eyelinux-kbdlight holds the keys dark: left to it");
    fresh_world(20); run(20); count(); press_keys(-1); press_keys(-1); int k2 = keys; run(30); int kstay = keys; ambient = 2000; run(20); int koff = keys; ambient = 20; run(20); ok(kstay == k2 && koff == 0 && near_(keys, k2, 6), "keyboard light key: %d stays, off in the bright, %d again after", k2, keys);
    fresh_world(20); run(20); for (int i = 0; i < 6; i++) { press_keys(-1); run(.2); } run(60); ambient = 600; run(20); ambient = 20; run(20); ok(keys == 0, "keys turned off by hand in the dark stay off there");
    fresh_world(600); run(20); press_keys(1); press_keys(1); int k3 = keys; run(60); ok(k3 > 0 && keys == k3, "keys turned on by hand in a bright room stay on (%d)", keys);

    // lock, blank, lid
    fresh_world(20); run(20); typing = false; run(5); lock_blank(); count(); run(600); int asleep = reads + writes[0] + writes[1]; ambient = 1500; lock_wake(); typing = true; first_write = NAN; double at = T; run(20);
    ok(!asleep && panel > 250 && first_write - at < 1.6, "locked and blank for 10 minutes: no reading, no write; woken in a bright room: follows after %.1f s, %d, keys %d", first_write - at, panel, keys);
    fresh_world(20); run(20); kbd.recheck = 0; typing = false; run(40); lock_blank(); run(60); lock_wake(); typing = true; run(20); ok(keys > 60, "blanked while the keys were dark: they come back (%d)", keys);
    int moved = 0; for (int i = 0; i < 30; i++) { fresh_world(150); run(20 + rnd()); count(); sensor_x = 0; ambient = .05; run(.6); lid(true); run(1.5); screen(false); run(30); moved += writes[0]; }
    ok(!moved, "lid closed, the sensor sees black 0.6 s before the lid is reported: no write in 30 tries");
    ambient = 2500; first_write = NAN; at = T; lid(false); run(.3); touch(); screen(true); typing = true; run(20); ok(panel > 300 && first_write - at < 2, "opened in a bright room: follows after %.1f s, %d", first_write - at, panel);
    fresh_world(150); run(20); screen(false); count(); run(3600); ok(!reads && next == NEVER, "screen off for an hour: not one wake-up");

    // a sensor that is not well
    const char *sick[] = { "", "errors", "zeros", "nonsense values", "one value forever" };
    for (int s = ERROR_; s <= FROZEN; s++) {
        fresh_world(150); sensor = s; frozen = 150; count(); run(3600); int r1 = reads, w1 = writes[0] + writes[1]; sensor = FINE; run(70); int p1 = panel; ambient = 3000; run(20);
        ok(!w1 && p1 == 210 && panel > 300 && (s == FROZEN || r1 < 80), "sensor gives %s from the start: nothing moves, %d readings an hour, works once it is well", sick[s], r1);
        fresh_world(150); run(30); sensor = s; frozen = 150; count(); run(3600); ok(!writes[0] && !writes[1] && panel == 210, "sensor gives %s later on: nothing moves", sick[s]);
    }
    fresh_world(3); run(20); sensor = ZERO; run(30); ok(panel >= 6 && panel < 210, "exactly 0 lux in a room that was dark already: believed, %d, not black", panel);
    // others
    fresh_world(150); run(20); refuse = true; ambient = 3000; count(); run(120); refuse = false; ambient = 160; run(100); ambient = 3000; run(20); ok(panel > 300 && strstr(logged, "Cannot set"), "levels cannot be set for two minutes: no crash, works again after");
    fresh_world(150); run(20); refuse = true; count(); for (int i = 0; i < 60; i++) { ambient = i % 2 ? 150 : 3000; run(10); } int asked = tried; ambient = 3000; run(60); refuse = false; run(65); ok(asked <= 11 && panel > 300, "levels cannot be set for 11 minutes: asks once a minute (%d times in 10), then catches up by itself, %d", asked, panel);
    fresh_world(150); run(20); count(); for (int i = 0; i < 200; i++) { panel = 300; ambient = i / 5 % 2 ? 20 : 2000; run(3); } ok(writes[0] < 700, "another program insists on 300 every 3 s while the light jumps: %d writes in 10 minutes, no endless fight", writes[0]);
    fresh_world(150); panel_floor = 20; run(20); ambient = .05; glow = 0; run(30); for (int i = 0; i < 12; i++) press(-1); run(5); panel = 20; count(); run(60); glow = .004; ok(!saves || saves <= 1, "a panel that refuses levels under 20 is not mistaken for the owner's hand");
    fresh_world(150); run(20); T += 3600; ambient = 2000; input_at = T; next = fmin(next, T); count(); run(10); ok(panel > 280, "stopped for an hour (sleep or a paused program): follows the new room at once, %d", panel);
    fresh_world(150); run(20); T += 3600; panel = 100; input_at = T; next = fmin(next, T); count(); run(20); int p100 = panel; ambient = 3000; run(20); ok(p100 == 100 && !saves && panel > 350, "the level changed while stopped: left alone, not learned; %d after the next change of light", panel);
    fresh_world(150); a.ends.dark_level = 1; have_saved = true; start(); memcpy(saved, a.curve, sizeof saved); default_curves(&a); ambient = .05; run(40); for (int i = 0; i < 5; i++) { press(-1); run(3); } ambient = 150; run(20); ambient = .05; run(40); ok(panel == 6, "a curve that asks for level 1 in the dark gets %d, the lowest the brightness keys give", panel);
    fresh_world(150); run(20); count(); run(3600); ok(!writes[0] && !writes[1] && reads < 3700, "steady room for an hour: no write, %.2f readings a second", reads / 3600.);
    ok(!black, "no level under 6 was ever written");
    printf("%d of %d checks passed\n", done - bad, done); return bad > 0;
}
