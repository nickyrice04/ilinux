// SPDX-License-Identifier: MIT
// Small PID 1 witness for an unmodified switch_root in QEMU. No host mode.
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/magic.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mount.h>
#include <sys/reboot.h>
#include <sys/stat.h>
#include <sys/statfs.h>
#include <sys/utsname.h>
#include <unistd.h>

static const char marker[] = "private fixture for Eyelinux QEMU v1\n";
static const char proof[] = "candidate reached Btrfs root\n";
static char buf[32768];

static int readfile(const char *path) {
    int fd = open(path, O_RDONLY | O_NOFOLLOW | O_CLOEXEC);
    if (fd < 0) return -1;
    size_t used = 0;
    while (used < sizeof buf - 1) {
        ssize_t n = read(fd, buf + used, sizeof buf - used - 1);
        if (!n) break;
        if (n < 0) { close(fd); return -1; }
        used += (size_t)n;
    }
    close(fd);
    buf[used] = 0;
    return (int)used;
}
static bool equalfile(const char *path, const char *value) {
    return readfile(path) == (int)strlen(value) && !strcmp(buf, value);
}

#define CHECK(expr) do { if (!(expr)) { \
    dprintf(1, "WITNESS FAIL line=%d errno=%d test=%s\n", __LINE__, errno, #expr); \
    goto stop; \
} } while (0)

int main(void) {
    const char *mods[] = { "apple_sart", "nvme_apple", "raid6_pq", "xor", "btrfs", NULL };
    struct utsname kernel;
    struct statfs fs;
    char file[160];
    bool recovering;
    if (getpid() != 1 || geteuid() != 0 || !equalfile("/bootlab.fixture", marker)) return 117;
    if (readfile("/proc/cmdline") <= 0 ||
        !strstr(buf, "bootlab.session=synthetic ") || !strstr(buf, "console=ttyAMA0")) return 118;
    recovering = strstr(buf, "bootlab.action=recover") != NULL;
    CHECK(recovering || strstr(buf, "bootlab.action=stage"));
    CHECK(strstr(buf, "rootflags=subvol=@ ") != NULL);
    CHECK(uname(&kernel) == 0 && !strcmp(kernel.machine,"aarch64"));
    CHECK(strstr(buf,kernel.release) != NULL && sysconf(_SC_PAGESIZE)==16384);
    CHECK(statfs("/", &fs)==0 && fs.f_type==BTRFS_SUPER_MAGIC);
    CHECK(equalfile("/sys/block/nvme0n1/queue/logical_block_size", "4096\n"));
    CHECK(equalfile("/sys/block/nvme0n1/queue/physical_block_size", "4096\n"));
    CHECK(readfile("/proc/self/mountinfo") > 0 && strstr(buf," /@ / rw") &&
          strstr(buf," - btrfs /dev/nvme0n1p1 "));
    dprintf(1,"WITNESS root=%s page=16384 nvme=4096 subvol=@ pid=1\n",kernel.release);
    CHECK(equalfile("/sys/module/module/parameters/sig_enforce", "Y\n"));
    for (int i=0;mods[i];i++) {
        snprintf(file,sizeof file,"/sys/module/%s/initstate",mods[i]);
        CHECK(equalfile(file,"live\n"));
        snprintf(file,sizeof file,"/sys/module/%s/taint",mods[i]);
        CHECK(readfile(file)>=0 && !strchr(buf,'E') && !strchr(buf,'O'));
        dprintf(1,"WITNESS module=%s live signed\n",mods[i]);
    }
    CHECK(readfile("/proc/sys/kernel/tainted")>0 && !(strtoul(buf,NULL,10)&(1UL<<13)));
    if (recovering) {
        CHECK(equalfile("/bootlab.out",proof));
    } else {
        int fd=open("/bootlab.out",O_WRONLY|O_CREAT|O_EXCL|O_CLOEXEC|O_NOFOLLOW,0600);
        CHECK(fd>=0);
        CHECK(write(fd,proof,sizeof proof-1)==(ssize_t)sizeof proof-1);
        CHECK(!fsync(fd) && !close(fd));
        fd=open("/",O_DIRECTORY|O_RDONLY|O_CLOEXEC);
        CHECK(fd>=0 && !fsync(fd) && !syncfs(fd) && !close(fd));
        CHECK(equalfile("/bootlab.out",proof));
    }
    sync();
    CHECK(mount(NULL,"/",NULL,MS_REMOUNT|MS_RDONLY,NULL)==0);
    dprintf(1,"WITNESS PASS %s\n",recovering ? "recover" : "stage");
stop:
    sync();
    reboot(RB_POWER_OFF);
    return 1;
}
