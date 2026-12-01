/* SPDX-License-Identifier: MIT */
#include <sys/vfs.h>
#include <linux/magic.h>

static int count_block_entries(const char *path)
{
    DIR *dir = opendir(path);
    if (!dir)
        return errno == ENOENT ? 0 : -1;
    int count = 0;
    struct dirent *entry;
    errno = 0;
    while ((entry = readdir(dir)) != NULL) {
        if (strcmp(entry->d_name, ".") && strcmp(entry->d_name, ".."))
            count++;
    }
    int failed = errno != 0;
    return closedir(dir) || failed ? -1 : count;
}

static void observe_storage(bool vm_control)
{
    struct statfs fs;
    int classes = -1, numbers = -1;
    if (vm_control) {
        sleep(1);
        printf("USB1 VIRTUAL DISKS virtio=%d nvme=%d\n",
               access("/sys/class/block/vda", F_OK) == 0,
               access("/sys/class/block/nvme0n1", F_OK) == 0);
    }
    if (!statfs("/sys", &fs) && fs.f_type == SYSFS_MAGIC &&
        access("/sys/class", R_OK) == 0 && access("/sys/dev", R_OK) == 0) {
        classes = count_block_entries("/sys/class/block");
        numbers = count_block_entries("/sys/dev/block");
    }
    printf("USB1 STORAGE block_class=%d block_numbers=%d\n", classes, numbers);
    if (classes || numbers) {
        puts("USB1 STORAGE STOP");
        for (;;) pause();
    }
}
