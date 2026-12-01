/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <unistd.h>

#include "ram2_config.h"

/* Only upstream's parser is under test. Any hardware/storage option is an error here. */
typedef unsigned char u8;
static char *chainload_spec, *boot_spec;
static bool stage1_chained;
static bool nvme_set_sart_var(const char *s) { (void)s; abort(); }
static void display_configure(const char *s) { (void)s; abort(); }
static void display_configure_second(const char *s) { (void)s; abort(); }
static void mitigations_configure(const char *s) { (void)s; abort(); }
#define CHAINLOADING 1
#define BUILD_TAG "test"
#define ARRAY_SIZE(array) (sizeof(array) / sizeof((array)[0]))
#include "upstream_config.inc"

static bool stationary(u8 **p) { (void)p; return true; }
static bool refuses(u8 **p) { (void)p; return false; }

int main(void)
{
    const size_t page = (size_t)sysconf(_SC_PAGESIZE);
    assert(page > RAM2_TAIL_BYTES);
    u8 *mapping = mmap(NULL, 2 * page, PROT_READ | PROT_WRITE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
    assert(mapping != MAP_FAILED);
    assert(!mprotect(mapping + page, page, PROT_NONE));
    u8 *input = mapping + page - RAM2_TAIL_BYTES;
    memcpy(input, RAM2_CONFIG_LINE, RAM2_LINE_BYTES);
    u8 *old = input;
    assert(check_var(&old) && old == input + RAM2_LINE_BYTES);
    assert(chosen_cnt == 2 && chosen[1] == (char *)input && input[RAM2_LINE_BYTES - 1] == 0);
    chosen_cnt = 1;
    input[RAM2_LINE_BYTES - 1] = '\n';

    struct ram2_config state = {0};
    input[RAM2_TAIL_BYTES - 1] = 1;
    assert(!ram2_parse_config(&state, input, RAM2_TAIL_BYTES, check_var));
    input[RAM2_TAIL_BYTES - 1] = 0;
    input[0] = 'X';
    assert(!ram2_parse_config(&state, input, RAM2_TAIL_BYTES, check_var));
    input[0] = 'c';
    assert(!mprotect(mapping, page, PROT_READ));
    assert(!ram2_parse_config(&state, input, RAM2_TAIL_BYTES - 1, check_var));
    assert(!ram2_parse_config(&state, input, RAM2_TAIL_BYTES + 1, check_var));
    assert(!ram2_parse_config(&state, input, RAM2_TAIL_BYTES, stationary));
    assert(!ram2_parse_config(&state, input, RAM2_TAIL_BYTES, refuses));
    assert(ram2_parse_config(&state, input, RAM2_TAIL_BYTES, check_var));
    assert(!ram2_parse_config(&state, input, RAM2_TAIL_BYTES, check_var));
    assert(config_seen && !config_lost && !config_lost_passed && chosen_cnt == 2);
    assert(chosen[1] == (char *)state.line && !memcmp(input, RAM2_CONFIG_LINE, RAM2_LINE_BYTES));
    assert(!munmap(mapping, 2 * page));
    assert(strlen(chosen[1]) == RAM2_LINE_BYTES - 1);
    assert(!memcmp(chosen[1], RAM2_CONFIG_LINE, RAM2_LINE_BYTES - 1));
    puts("PASS upstream mutation, read-only input at guard page, lifetime, duplicate and malformed inputs");
    return 0;
}
