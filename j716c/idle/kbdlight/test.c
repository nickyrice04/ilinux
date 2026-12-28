// SPDX-License-Identifier: MIT
#include "policy.h"
#include <stdlib.h>
static int hw, record, sets; static bool broken;
static int level_get(void) { return broken ? -1 : hw; }
static int level_set(int n) { sets++; if (broken) return -1; hw = n; return 0; }
static void remember(int n) { record = n; }
static int fails;
#define CHECK(c) do { if (!(c)) { printf("FAIL line %d: %s\n", __LINE__, #c); fails++; } } while (0)
int main(void) {
    if (!freopen("/dev/null", "w", stderr)) return 1;
    struct light l = {.apply = true};
    hw = 105; light_off(&l); CHECK(hw == 0 && record == 105);
    light_on(&l); CHECK(hw == 105 && record == 0 && l.recheck == 5);
    for (int i = 0; i < 9; i++) light_check(&l);
    CHECK(hw == 105 && l.recheck == 0);
    // Unlock puts the saved 0 back after us.
    light_off(&l); light_on(&l); light_check(&l); hw = 0; light_check(&l); CHECK(hw == 105 && l.recheck == 0);
    // Unlock ran before us.
    light_off(&l); hw = 0; light_on(&l); CHECK(hw == 105);
    // The user turned it down or off by key within the window: kept.
    light_on(&l); light_check(&l); hw = 80; light_check(&l); CHECK(hw == 80 && l.recheck == 0);
    // Off by choice before idle: stays off, nothing recorded.
    l = (struct light){.apply = true}; hw = 0; sets = 0; light_off(&l); light_on(&l); CHECK(hw == 0 && sets == 0 && record == 0);
    // Changed while we hold it off: kept.
    hw = 105; light_off(&l); hw = 50; light_on(&l); CHECK(hw == 50 && record == 0);
    // Already at a very low level chosen by hand: a drop to 0 is not second-guessed.
    l = (struct light){.apply = true}; hw = 20; light_off(&l); light_on(&l); hw = 0; light_check(&l); CHECK(hw == 0);
    // Two idle events in a row do not lose the level.
    l = (struct light){.apply = true}; hw = 105; light_off(&l); light_off(&l); light_on(&l); CHECK(hw == 105);
    // Failure to switch off or on is not mistaken for success.
    l = (struct light){.apply = true}; hw = 105; broken = true; light_off(&l); CHECK(!l.before && record == 0);
    broken = false; light_off(&l); broken = true; light_on(&l); CHECK(l.before == 105 && record == 105);
    broken = false; light_on(&l); CHECK(hw == 105 && record == 0);
    // Lid closed: off at once, and no key or touch brings it back until it opens.
    l = (struct light){.apply = true}; hw = 105; light_hold(&l); CHECK(hw == 0 && record == 105);
    light_on(&l); CHECK(hw == 0); light_off(&l); light_on(&l); CHECK(hw == 0);
    light_release(&l); CHECK(hw == 105 && record == 0 && l.recheck == 60);
    // The unlock puts 0 back half a minute later.
    for (int i = 0; i < 30; i++) light_check(&l);
    hw = 0; light_check(&l); CHECK(hw == 105 && l.recheck == 0);
    // Already dark from idling when the lid closes; and off by choice stays off.
    light_off(&l); light_hold(&l); CHECK(hw == 0); light_release(&l); CHECK(hw == 105);
    hw = 0; light_hold(&l); light_release(&l); CHECK(hw == 0 && l.recheck <= 60 && !l.before);
    // Turned off by hand after opening: a step at a time, not second-guessed.
    l = (struct light){.apply = true}; hw = 105; light_hold(&l); light_release(&l); hw = 80; light_check(&l); hw = 0; light_check(&l); CHECK(hw == 0);
    // Dry run never writes.
    l = (struct light){0}; hw = 105; sets = 0; light_off(&l); light_on(&l); light_hold(&l); light_release(&l); CHECK(sets == 0 && hw == 105);
    puts(fails ? "FAILED" : "policy: all checks passed");
    return fails != 0;
}
