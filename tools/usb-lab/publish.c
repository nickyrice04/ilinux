/* SPDX-License-Identifier: MIT */
#include <stdio.h>
#include <string.h>

/* Atomically publish a completed directory on the same APFS volume. */
int main(int argc, char **argv)
{
    const char *prefix = "/System/Volumes/Data/.ilinux-usb1.";
    if (argc != 3 || strncmp(argv[1], prefix, strlen(prefix)) ||
        strchr(argv[1] + strlen(prefix), '/') ||
        strcmp(argv[2], "/System/Volumes/Data/iLinux-USB1"))
        return 2;
    return renamex_np(argv[1], argv[2], RENAME_EXCL) == 0 ? 0 : 1;
}
