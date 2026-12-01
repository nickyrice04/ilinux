/* SPDX-License-Identifier: MIT */
#ifndef ILINUX_J716C_AURA_DIAG_H
#define ILINUX_J716C_AURA_DIAG_H

#define ILINUX_DIAG_TAG "J716C-26B131-RAM1"
#define ILINUX_ANS_PATH "/soc@200000000/nvme@45dcc0000"
#define ILINUX_SART_PATH "/soc@200000000/iommu@41dc50000"

static int ilinux_has_prefix(const char *value, int length, const char *prefix)
{
    size_t size = strlen(prefix);
    return length >= 0 && (size_t)length >= size && !memcmp(value, prefix, size);
}

static int ilinux_disabled(const void *tree, int node)
{
    int length;
    const char *value = fdt_getprop(tree, node, "status", &length);
    return value && length == sizeof("disabled") && !memcmp(value, "disabled", sizeof("disabled"));
}

static int ilinux_fdt_u32_matches(const void *tree, int node, const char *name, uint32_t expected)
{
    int length;
    const fdt32_t *value = fdt_getprop(tree, node, name, &length);
    return value && length == sizeof(*value) && fdt32_ld(value) == expected;
}

/* The DT already reflects Aura's final platform fixups. Enforce the
 * diagnostic profile on the tree Linux will consume, without probing devices. */
static int ilinux_finalize_diagnostic_dt(void *tree, int capacity)
{
    int ans, sart, size, node, count = 0, sart_count = 0;
    const fdt32_t *ref;
    const char *model, *chip;
    uint32_t sart_handle;

    if (fdt_check_full(tree, capacity))
        return -1;
    model = fdt_stringlist_get(tree, 0, "compatible", 0, &size);
    if (!model || size != sizeof("apple,j716c") - 1 || memcmp(model, "apple,j716c", size))
        return -1;
    chip = fdt_stringlist_get(tree, 0, "compatible", 1, &size);
    if (!chip || size != sizeof("apple,t6050") - 1 || memcmp(chip, "apple,t6050", size))
        return -1;
    ans = fdt_path_offset(tree, ILINUX_ANS_PATH);
    sart = fdt_path_offset(tree, ILINUX_SART_PATH);
    if (ans < 0 || sart < 0 ||
        fdt_node_check_compatible(tree, ans, "apple,t6050-nvme-ans2") ||
        fdt_node_check_compatible(tree, sart, "apple,t6050-sart") ||
        !ilinux_disabled(tree, ans))
        return -1;
    ref = fdt_getprop(tree, ans, "apple,sart", &size);
    if (!ref || size != sizeof(*ref))
        return -1;
    sart_handle = fdt32_ld(ref);
    if (!sart_handle || fdt_node_offset_by_phandle(tree, sart_handle) != sart ||
        !ilinux_fdt_u32_matches(tree, sart, "phandle", sart_handle) ||
        (fdt_getprop(tree, sart, "linux,phandle", NULL) &&
         !ilinux_fdt_u32_matches(tree, sart, "linux,phandle", sart_handle)) ||
        fdt_open_into(tree, tree, capacity))
        return -1;

    for (node = fdt_next_node(tree, -1, NULL); node >= 0;
         node = fdt_next_node(tree, node, NULL)) {
        int disable = 0, storage = 0, length, lists;
        const char *entry = fdt_getprop(tree, node, "compatible", &length);

        if (ilinux_fdt_u32_matches(tree, node, "phandle", sart_handle) ||
            ilinux_fdt_u32_matches(tree, node, "linux,phandle", sart_handle))
            ++sart_count;
        if (!entry && length != -FDT_ERR_NOTFOUND)
            return -1;
        if (entry) {
            lists = fdt_stringlist_count(tree, node, "compatible");
            if (lists <= 0)
                return -1;
            for (int index = 0; index < lists; ++index) {
                entry = fdt_stringlist_get(tree, node, "compatible", index, &length);
                if (!entry)
                    return -1;
                if (length >= 9 && ilinux_has_prefix(entry, length, "apple,") &&
                    !memcmp(entry + length - 9, "nvme-ans2", 9))
                    storage = 1;
                disable |= ilinux_has_prefix(entry, length, "apple,t6050-usb4-") ||
                           ilinux_has_prefix(entry, length, "apple,t6050-sep") ||
                           ilinux_has_prefix(entry, length, "apple,t6050-isp");
            }
        }
        /* A prior node mutation may move this node, so identify it by
         * path again when an ANS-compatible entry is found. */
        if (storage && (++count != 1 || node != fdt_path_offset(tree, ILINUX_ANS_PATH)))
            return -1;
        if (fdt_getprop(tree, node, "apple,thunderbolt-drom", NULL) &&
            fdt_nop_property(tree, node, "apple,thunderbolt-drom"))
            return -1;
        if (disable && !ilinux_disabled(tree, node) &&
            fdt_setprop_string(tree, node, "status", "disabled"))
            return -1;
    }
    return node == -FDT_ERR_NOTFOUND && count == 1 && sart_count == 1 && !fdt_pack(tree) ? 0 : -1;
}

#endif
