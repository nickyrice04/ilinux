/* SPDX-License-Identifier: MIT */
/* A read-only specimen check. The builder copies and pins both dependencies. */
#include "core.c"
#include "buffer_proposal.c"

static bool stable_regular_file(const struct stat *before, const struct stat *after) {
    return S_ISREG(after->st_mode) &&
        before->st_dev == after->st_dev && before->st_ino == after->st_ino &&
        before->st_mode == after->st_mode && before->st_nlink == after->st_nlink &&
        before->st_size == after->st_size &&
        before->st_mtimespec.tv_sec == after->st_mtimespec.tv_sec &&
        before->st_mtimespec.tv_nsec == after->st_mtimespec.tv_nsec &&
        before->st_ctimespec.tv_sec == after->st_ctimespec.tv_sec &&
        before->st_ctimespec.tv_nsec == after->st_ctimespec.tv_nsec;
}

static ssize_t read_at(int fd, void *buffer, size_t size, off_t offset) {
    ssize_t result;
    do {
        result = pread(fd, buffer, size, offset);
    } while (result < 0 && errno == EINTR);
    return result;
}

static bool read_specimen(int fd, uint8_t **bytes, size_t *size) {
    struct stat before, after;
    if (fd < 0 || fstat(fd, &before) || !S_ISREG(before.st_mode) ||
        before.st_size <= 0 || (uint64_t)before.st_size > FILE_LIMIT) {
        return false;
    }
    size_t bound = (size_t)before.st_size;
    uint8_t *data = malloc(bound);
    if (!data) return false;
    size_t offset = 0;
    while (offset < bound) {
        size_t request = bound - offset;
        if (request > 1024 * 1024) request = 1024 * 1024;
        ssize_t received = read_at(fd, data + offset, request, (off_t)offset);
        if (received <= 0) break;
        offset += (size_t)received;
    }
    uint8_t extra;
    if (offset != bound || read_at(fd, &extra, 1, (off_t)bound) != 0 ||
        fstat(fd, &after) || !stable_regular_file(&before, &after)) {
        free(data);
        return false;
    }
    *bytes = data;
    *size = bound;
    return true;
}

static int supplied_descriptor(const char *text) {
    if (!*text) return -1;
    unsigned number = 0;
    for (const char *digit = text; *digit; ++digit) {
        if (*digit < '0' || *digit > '9') return -1;
        unsigned value = (unsigned)(*digit - '0');
        if (number > ((unsigned)INT_MAX - value) / 10) return -1;
        number = number * 10 + value;
    }
    return (int)number;
}

static void report(const Identity *identity, const char *reason) {
    bool exact = identity && identity->exact && !strcmp(identity->identity, "CANDIDATE");
    printf("{\"schema\":\"ilinux-ram1-candidate-classifier-v1\",\"status\":\"%s\","
           "\"exact_ram1\":%s,\"format\":\"%s\",\"codec\":\"%s\",\"logical_bytes\":",
           identity ? "OBSERVED" : "REFUSED", exact ? "true" : "false",
           identity ? identity->framing : "UNCLASSIFIED", identity ? identity->codec : "NONE");
    if (identity && identity->raw_bytes) printf("%zu", identity->raw_bytes);
    else printf("null");
    printf(",\"reason\":\"%s\"}\n", reason);
}

int main(int argc, char **argv) {
    int fd = -1;
    if (argc == 3 && !strcmp(argv[1], "--file")) fd = secure_open(argv[2], false);
    else if (argc == 3 && !strcmp(argv[1], "--fd")) fd = supplied_descriptor(argv[2]);
    else {
        report(NULL, "ARGUMENT_REFUSED");
        return 2;
    }
    uint8_t *bytes;
    size_t size;
    bool accepted = read_specimen(fd, &bytes, &size);
    if (fd >= 0) close(fd);
    if (!accepted) {
        report(NULL, "FILE_REFUSED");
        return 2;
    }
    Identity identity;
    const char *reason;
    bool classified = identity_buffer31av((Bytes){bytes, size}, &identity, &reason);
    free(bytes);
    if (!classified) {
        report(NULL, reason);
        return 2;
    }
    bool exact = identity.exact && !strcmp(identity.identity, "CANDIDATE");
    report(&identity, exact ? "EXACT_RAM1" : "NOT_EXACT");
    return 0;
}
