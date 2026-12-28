// SPDX-License-Identifier: MIT
#ifndef KBD_POLICY_H
#define KBD_POLICY_H
#include <stdbool.h>
#include <stdio.h>

// Provided by the program or by the test.
static int level_get(void);         // current level, negative on error
static int level_set(int level);    // 0 on success
static void remember(int level);    // crash record: level to bring back, 0 clears it

struct light {
    bool apply;
    int before;   // > 0 while we hold the light off
    int recheck;  // seconds left to watch for the lock screen putting 0 back
    int last;     // level we brought back
    bool held;    // the lid is closed: dark whatever the keys and trackpad report
};

static void light_off(struct light *l) {
    l->recheck = 0;
    if (l->before) return;
    int now = level_get();
    if (now <= 0) return;           // already dark or unreadable
    if (!l->apply) { printf("Idle, would turn off from %d\n", now); return; }
    remember(now);
    if (level_set(0)) { remember(0); fputs("Cannot turn the light off\n", stderr); return; }
    l->before = now;
    printf("Off from %d\n", now);
}

static void light_on(struct light *l) {
    if (!l->before || l->held) return;
    int now = level_get(), before = l->before;
    if (now > 0) {                  // someone chose a level meanwhile: keep it
        puts("Level changed by hand, kept");
        l->before = 0;
        remember(0);
        return;
    }
    if (level_set(before)) { fputs("Cannot bring the light back\n", stderr); return; }
    l->before = 0;
    remember(0);
    l->last = before;
    // Omarchy's unlock brings back the level it saved at blanking, which is 0
    // when the light was already off. Watch for that for a few seconds.
    l->recheck = 5;
    printf("Back to %d\n", before);
}

// Once a second, only while recheck > 0. The brightness keys move in steps of
// 25, so a drop straight to 0 in this window is the unlock script.
static void light_check(struct light *l) {
    if (l->recheck <= 0) return;
    l->recheck--;
    int now = level_get();
    if (now == 0 && l->last > 25) {
        if (!level_set(l->last)) puts("Back again after unlock");
        l->recheck = 0;
    } else if (now != l->last) {
        l->recheck = 0;             // changed by hand
    }
}

// Lid closed, and open again. After opening, the lock screen can put its 0 back
// as late as the unlock, so watch for a minute.
static void light_hold(struct light *l) {
    if (l->apply) l->held = true;
    light_off(l);
}
static void light_release(struct light *l) {
    l->held = false;
    light_on(l);
    if (l->recheck) l->recheck = 60;
}
#endif
