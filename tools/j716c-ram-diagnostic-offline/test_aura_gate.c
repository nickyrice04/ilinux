/* SPDX-License-Identifier: MIT */
/* Isolated VM fixture for the diagnostic guard and the pinned Aura libfdt. */
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include "libfdt.h"
#include "ilinux_diag.h"

#define MAX_DTB_BYTES (4u * 1024 * 1024)
#define DT_SPARE (6u * 16 * 1024)
#define PATH_SIZE 256
#define MAX_AUX_NODES 32

#define CHECK(condition)                                                   \
    do {                                                                   \
        if (!(condition)) {                                                \
            fprintf(stderr, "Fixture check failed at C line %d\n", __LINE__); \
            exit(1);                                                       \
        }                                                                  \
    } while (0)

static int has_prefix(const char *text, const char *prefix)
{
    return strncmp(text, prefix, strlen(prefix)) == 0;
}

static unsigned aux_paths(const void *tree, char paths[MAX_AUX_NODES][PATH_SIZE])
{
    int node;
    unsigned count = 0;

    for (node = fdt_next_node(tree, -1, NULL); node >= 0;
         node = fdt_next_node(tree, node, NULL)) {
        int entries = fdt_stringlist_count(tree, node, "compatible");
        if (entries == -FDT_ERR_NOTFOUND)
            continue;
        CHECK(entries > 0);
        for (int index = 0; index < entries; ++index) {
            const char *entry = fdt_stringlist_get(tree, node, "compatible", index, NULL);
            CHECK(entry);
            if (!has_prefix(entry, "apple,t6050-usb4-") &&
                !has_prefix(entry, "apple,t6050-sep") &&
                !has_prefix(entry, "apple,t6050-isp"))
                continue;
            CHECK(count < MAX_AUX_NODES);
            CHECK(!fdt_get_path(tree, node, paths[count], PATH_SIZE));
            ++count;
            break;
        }
    }
    CHECK(node == -FDT_ERR_NOTFOUND);
    return count;
}

static int contains_bytes(const void *tree, const char *pattern)
{
    const unsigned char *bytes = tree;
    size_t length = strlen(pattern);
    size_t size = fdt_totalsize(tree);

    for (size_t offset = 0; offset + length <= size; ++offset)
        if (!memcmp(bytes + offset, pattern, length))
            return 1;
    return 0;
}

int main(int argc, char **argv)
{
    static const char root_drom[] = "ilinux-synthetic-runtime-drom-root";
    static const char child_drom[] = "ilinux-synthetic-runtime-drom-child";
    char paths[MAX_AUX_NODES][PATH_SIZE];
    CHECK(argc == 3);
    FILE *input = fopen(argv[1], "rb");
    CHECK(input);
    CHECK(!fseek(input, 0, SEEK_END));
    long size = ftell(input);
    CHECK(size >= 40 && size <= MAX_DTB_BYTES);
    CHECK(!fseek(input, 0, SEEK_SET));
    int capacity = (int)size + DT_SPARE;
    void *original = malloc(size);
    void *test = malloc(capacity);
    CHECK(original && test);
    CHECK(fread(original, 1, size, input) == (size_t)size);
    CHECK(!fclose(input));
    CHECK(!fdt_check_full(original, size));

    CHECK(!fdt_open_into(original, test, capacity));
    CHECK(!fdt_pack(test));
    CHECK(!ilinux_finalize_diagnostic_dt(test, capacity));
    puts("PASS: packed projected input");

    CHECK(!fdt_open_into(original, test, capacity));
    int ans = fdt_path_offset(test, ILINUX_ANS_PATH);
    CHECK(ans >= 0);
    CHECK(!fdt_setprop_string(test, ans, "status", "okay"));
    CHECK(ilinux_finalize_diagnostic_dt(test, capacity) == -1);
    puts("PASS: enabled ANS refused");

    CHECK(!fdt_open_into(original, test, capacity));
    int duplicate = fdt_add_subnode(test, 0, "fixture-ans@1");
    CHECK(duplicate >= 0);
    CHECK(!fdt_setprop_string(test, duplicate, "compatible", "apple,nvme-ans2"));
    CHECK(!fdt_setprop_string(test, duplicate, "status", "disabled"));
    CHECK(ilinux_finalize_diagnostic_dt(test, capacity) == -1);
    puts("PASS: duplicate ANS refused");

    CHECK(!fdt_open_into(original, test, capacity));
    int sart = fdt_path_offset(test, ILINUX_SART_PATH);
    CHECK(sart >= 0);
    uint32_t sart_handle = fdt_get_phandle(test, sart);
    CHECK(sart_handle && sart_handle != 0xf000u);
    duplicate = fdt_add_subnode(test, 0, "fixture-sart-shadow");
    CHECK(duplicate >= 0);
    CHECK(!fdt_setprop_u32(test, duplicate, "phandle", 0xf000u));
    CHECK(!fdt_setprop_u32(test, duplicate, "linux,phandle", sart_handle));
    CHECK(ilinux_finalize_diagnostic_dt(test, capacity) == -1);
    puts("PASS: duplicate SART alias refused");

    CHECK(!fdt_open_into(original, test, capacity));
    unsigned auxiliary = aux_paths(test, paths);
    CHECK(auxiliary == 9);
    for (unsigned index = 0; index < auxiliary; ++index) {
        int node = fdt_path_offset(test, paths[index]);
        CHECK(node >= 0);
        CHECK(!fdt_setprop_string(test, node, "status", "okay"));
    }
    CHECK(!fdt_setprop_string(test, 0, "apple,thunderbolt-drom", root_drom));
    int node = fdt_path_offset(test, paths[0]);
    CHECK(node >= 0);
    CHECK(!fdt_setprop_string(test, node, "apple,thunderbolt-drom", child_drom));
    CHECK(!fdt_pack(test));
    CHECK(contains_bytes(test, root_drom) && contains_bytes(test, child_drom));
    CHECK(!ilinux_finalize_diagnostic_dt(test, capacity));
    CHECK(!fdt_getprop(test, 0, "apple,thunderbolt-drom", NULL));
    CHECK(!contains_bytes(test, root_drom) && !contains_bytes(test, child_drom));
    for (unsigned index = 0; index < auxiliary; ++index) {
        int length;
        node = fdt_path_offset(test, paths[index]);
        CHECK(node >= 0);
        const char *value = fdt_getprop(test, node, "status", &length);
        CHECK(value && length == sizeof("disabled") &&
              !memcmp(value, "disabled", sizeof("disabled")));
        CHECK(!fdt_getprop(test, node, "apple,thunderbolt-drom", NULL));
    }
    puts("PASS: nine auxiliary exclusions and DROM value removal");

    FILE *output = fopen(argv[2], "wbx");
    CHECK(output);
    CHECK(fwrite(test, 1, fdt_totalsize(test), output) == fdt_totalsize(test));
    CHECK(!fclose(output));
    free(test);
    free(original);
    return 0;
}
