/* SPDX-License-Identifier: MIT */
/* Compiled into the pinned RAM collector's translation unit. */
#include <stdbool.h>

#define J716C_BUILD_TAG "J716C-26B131-RAM1"
#define J716C_LOADER_MATCH "20457.41.3"
#define J716C_ONLINE_PATH "/sys/devices/system/cpu/online"
#define J716C_LOADER_PATH "/proc/device-tree/chosen/asahi,iboot2-version"
#define J716C_ANS_PATH "/proc/device-tree/soc@200000000/nvme@45dcc0000/status"

struct j716c_topology {
    int online, performance, super, unknown;
    int passed_performance, passed_super, passed_missing;
};

static struct j716c_topology j716c_cpus;
static const char *j716c_ans = "UNKNOWN";
static const char *j716c_loader_result = "UNKNOWN";
static char j716c_loader[33] = "UNKNOWN";
static char j716c_kernel[65] = "UNKNOWN";

/* A full buffer always refuses. Reserve enough for the exact property and EOF. */
static ssize_t j716c_read(const char *path, char *data, size_t size)
{
    int fd = open(path, O_RDONLY | O_CLOEXEC | O_NOFOLLOW);
    if (fd < 0)
        return -1;

    size_t used = 0;
    while (used < size) {
        ssize_t length = read(fd, data + used, size - used);
        if (!length) {
            close(fd);
            return (ssize_t)used;
        }
        if (length < 0) {
            if (errno == EINTR)
                continue;
            break;
        }
        used += (size_t)length;
    }
    close(fd);
    return -1;
}

static bool j716c_number(const char **position, const char *end, int *value)
{
    const char *p = *position;
    if (p == end || *p < '0' || *p > '9')
        return false;
    if (*p == '0' && p + 1 < end && p[1] >= '0' && p[1] <= '9')
        return false;
    int n = 0;
    while (p < end && *p >= '0' && *p <= '9') {
        n = 10 * n + (*p++ - '0');
        if (n >= CPU_SETSIZE)
            return false;
    }
    *value = n;
    *position = p;
    return true;
}

static bool j716c_online_set(const char *text, size_t size, cpu_set_t *result)
{
    if (!size)
        return false;
    const char *end = text + size;
    if (end[-1] == '\n')
        --end;
    int previous = -1;
    CPU_ZERO(result);
    do {
        int start, last;
        if (!j716c_number(&text, end, &start) || start <= previous)
            return false;
        last = start;
        if (text < end && *text == '-') {
            ++text;
            if (!j716c_number(&text, end, &last) || last <= start)
                return false;
        }
        for (int cpu = start; cpu <= last; ++cpu)
            CPU_SET(cpu, result);
        if (text == end)
            return true;
        if (*text++ != ',')
            return false;
        previous = last;
    } while (text < end);
    return false;
}

static int j716c_slot(uint64_t id)
{
    /* DT MPIDRs for two six-core Performance clusters and one Super cluster. */
    const uint64_t first[] = { 0x40000, 0x40100, 0x10200 };
    for (size_t i = 0; i < sizeof(first) / sizeof(first[0]); ++i)
        if (id >= first[i] && id < first[i] + 6)
            return 6 * (int)i + (int)(id - first[i]);
    return -1;
}

static void j716c_add_cpu(struct j716c_topology *topology, unsigned *seen,
                          int slot, bool passed)
{
    if (slot < 0 || (*seen & (1U << slot))) {
        ++topology->unknown;
        return;
    }
    *seen |= 1U << slot;
    if (slot < 12) {
        ++topology->performance;
        topology->passed_performance += passed;
    } else {
        ++topology->super;
        topology->passed_super += passed;
    }
}

static struct j716c_topology j716c_topology_read(bool native)
{
    struct j716c_topology topology = { .online = -1 };
    cpu_set_t set;
    char online[512];
    ssize_t count = j716c_read(J716C_ONLINE_PATH, online, sizeof(online));
    if (count < 0 || !j716c_online_set(online, (size_t)count, &set))
        return topology;

    topology.online = CPU_COUNT(&set);
    if (topology.online > MAX_WORKERS) {
        topology.unknown = topology.online;
        return topology;
    }

    unsigned seen = 0;
    for (int cpu = 0; cpu < CPU_SETSIZE; ++cpu) {
        bool passed = CPU_ISSET(cpu, &passed_cpus);
        if (!CPU_ISSET(cpu, &set)) {
            topology.passed_missing += passed;
            continue;
        }
        if (!native)
            continue;
        char path[96], data[9];
        snprintf(path, sizeof(path), "/sys/devices/system/cpu/cpu%d/of_node/reg", cpu);
        int slot = -1;
        if (j716c_read(path, data, sizeof(data)) == 8) {
            uint64_t id = 0;
            for (size_t i = 0; i < 8; ++i)
                id = (id << 8) | (unsigned char)data[i];
            slot = j716c_slot(id);
        }
        j716c_add_cpu(&topology, &seen, slot, passed);
    }
    return topology;
}

static bool j716c_firmware(const char *data, size_t length)
{
    if (length < sizeof("mBoot-0.0.0") || length > 32 || data[length - 1] ||
        (memcmp(data, "mBoot-", 6) && memcmp(data, "iBoot-", 6)))
        return false;
    unsigned components = 1, digits = 0;
    for (size_t i = 6; i + 1 < length; ++i) {
        char c = data[i];
        if (c >= '0' && c <= '9') {
            if (++digits > 6)
                return false;
        } else if (c == '.' && digits && components < 5) {
            ++components;
            digits = 0;
        } else {
            return false;
        }
    }
    return components >= 3 && digits;
}

static bool j716c_loader_matches(const char *data)
{
    return !strcmp(data + 6, J716C_LOADER_MATCH);
}

static const char *j716c_ans_state(const char *data, ssize_t length)
{
    if (length < 0)
        return "UNKNOWN";
    if (length == (ssize_t)sizeof("disabled") && !memcmp(data, "disabled", sizeof("disabled")))
        return "DISABLED";
    return "UNEXPECTED";
}

static void j716c_heading(bool native, const char *stage, bool clear)
{
    if (native && clear && isatty(STDOUT_FILENO))
        fputs("\033[2J\033[H", stdout);
    fprintf(stdout, "\n+------------------------------------------------------------+\n"
                    "    %s    %s\n"
                    "    %s\n"
                    "+------------------------------------------------------------+\n",
            J716C_BUILD_TAG, stage, native ? "APPLE J716C" : "GENERIC ARM64 VM CONTROL");
}

static void j716c_begin(bool native)
{
    struct utsname kernel;
    if (!uname(&kernel)) {
        size_t length = strlen(kernel.release);
        if (length && length < sizeof(j716c_kernel) &&
            strspn(kernel.release, "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
                                   "abcdefghijklmnopqrstuvwxyz.+-_") == length)
            memcpy(j716c_kernel, kernel.release, length + 1);
    }
    if (native) {
        char data[33];
        ssize_t count = j716c_read(J716C_LOADER_PATH, data, sizeof(data));
        if (count >= 0 && j716c_firmware(data, (size_t)count)) {
            memcpy(j716c_loader, data, (size_t)count);
            j716c_loader_result = j716c_loader_matches(data) ? "MATCH" : "OTHER";
        }
        count = j716c_read(J716C_ANS_PATH, data, sizeof(data));
        j716c_ans = j716c_ans_state(data, count);
    }
    j716c_heading(native, "LINUX PID 1 STARTED", false);
    fprintf(stdout, "    Kernel %s\n    OS loader %s (%s)\n    Onboard ANS DT %s\n",
            j716c_kernel, j716c_loader, j716c_loader_result, j716c_ans);
    fflush(stdout);
}

static void j716c_observe(bool native)
{
    j716c_cpus = j716c_topology_read(native);
}

static void j716c_summary(bool native, int seconds, bool complete)
{
    const struct j716c_topology *cpu = &j716c_cpus;
    const char *timers = observed.timer_failures ? "FAIL" :
        observed.created > 0 && observed.timers_checked == observed.created ? "PASS" : "INCOMPLETE";
    const char *memory = observed.memory_result < 0 ? "NOT RUN" :
        observed.memory_result ? "FAIL" : "PASS";
    const char *work = observed.worker_result < 0 ? "NOT RUN" :
        observed.worker_result == 2 ? "TIMEOUT" : observed.worker_result ? "FAIL" : "PASS";

    j716c_heading(native, complete ? "COLLECTION COMPLETE" : "CPU AND RAM CHECK", complete);
    if (cpu->online < 0)
        fprintf(stdout, "    CPUs online UNKNOWN    workers passed %d\n", observed.passed);
    else
        fprintf(stdout, "    CPUs online %d    workers passed %d\n", cpu->online, observed.passed);
    if (native && cpu->online >= 0) {
        fprintf(stdout, "    Performance %2d online / %2d workers passed  (of 12)\n",
                cpu->performance, cpu->passed_performance);
        fprintf(stdout, "    Super       %2d online / %2d workers passed  (of  6)\n",
                cpu->super, cpu->passed_super);
        fprintf(stdout, "    DT core IDs incomplete %d    no longer online %d\n",
                cpu->unknown, cpu->passed_missing);
    }
    fprintf(stdout, "    Worker check %s    Worker timers %s\n", work, timers);
    fprintf(stdout, "    64 MiB RAM checksum %s\n", memory);
    fprintf(stdout, "    Heartbeat %2d / 60 s    worker overlap %llu ms\n",
            seconds, (unsigned long long)(observed.overlap_ns / 1000000));
    fprintf(stdout, "    Kernel %s\n    OS loader %s (%s)\n    Onboard ANS DT %s\n",
            j716c_kernel, j716c_loader, j716c_loader_result, j716c_ans);
    if (complete)
        fputs("    Waiting for operator return\n", stdout);
    fflush(stdout);
}

static int j716c_selftest(void)
{
    const char matched[] = "mBoot-" J716C_LOADER_MATCH;
    const char alias[] = "iBoot-" J716C_LOADER_MATCH, valid[] = "iBoot-20457.41.3.0.1";
    const char injected[] = "mBoot-20457.41.3\0x", extra[] = "mBoot-20457.41.3.";
    const char too_wide[] = "mBoot-1234567.1.2";
    cpu_set_t cpus;
    if (!j716c_firmware(matched, sizeof(matched)) || !j716c_firmware(alias, sizeof(alias)) ||
        !j716c_firmware(valid, sizeof(valid)) || !j716c_loader_matches(matched) ||
        !j716c_loader_matches(alias) || j716c_loader_matches(valid) ||
        j716c_firmware(matched, sizeof(matched) - 1) ||
        j716c_firmware(injected, sizeof(injected)) || j716c_firmware(extra, sizeof(extra)) ||
        j716c_firmware(too_wide, sizeof(too_wide)) || j716c_firmware("anything", 0) ||
        strcmp(j716c_ans_state("disabled", sizeof("disabled")), "DISABLED") ||
        strcmp(j716c_ans_state("disabled", sizeof("disabled") - 1), "UNEXPECTED") ||
        strcmp(j716c_ans_state("okay", 5), "UNEXPECTED") ||
        strcmp(j716c_ans_state(NULL, -1), "UNKNOWN"))
        return 1;

    if (!j716c_online_set("0-4,7,9-17\n", 11, &cpus) || CPU_COUNT(&cpus) != 15 ||
        CPU_ISSET(5, &cpus) || !CPU_ISSET(17, &cpus) ||
        j716c_online_set("1-2,2\n", 6, &cpus) || j716c_online_set("0-", 2, &cpus) ||
        j716c_online_set("2,", 2, &cpus) || j716c_online_set("1,0", 3, &cpus) ||
        j716c_online_set("1024", 4, &cpus) || j716c_online_set("01", 2, &cpus))
        return 1;

    struct j716c_topology topology = { 0 };
    unsigned seen = 0;
    j716c_add_cpu(&topology, &seen, j716c_slot(0x40000), true);
    j716c_add_cpu(&topology, &seen, j716c_slot(0x40105), false);
    j716c_add_cpu(&topology, &seen, j716c_slot(0x10205), true);
    j716c_add_cpu(&topology, &seen, j716c_slot(0x10205), true);
    j716c_add_cpu(&topology, &seen, j716c_slot(0x10206), true);
    if (topology.performance != 2 || topology.super != 1 || topology.unknown != 2 ||
        topology.passed_performance != 1 || topology.passed_super != 1)
        return 1;
    puts("{\"test\":\"j716c_evidence\",\"result\":\"PASS\"}");
    return 0;
}
