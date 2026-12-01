/* SPDX-License-Identifier: MIT */
/* Replay the pinned RAM-only stream with Aura's libfdt and tinf in VM userspace. */
#include <assert.h>
#include <fcntl.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>
#include "libfdt/libfdt.h"
#include "payload_profile.h"
#include "tinf/tinf.h"
#include "ram2_config.h"

struct input {
    const unsigned char *data;
    size_t bytes;
};

static struct input open_input(const char *name)
{
    struct stat st;
    int fd = open(name, O_RDONLY | O_NOFOLLOW);
    assert(fd >= 0 && !fstat(fd, &st) && S_ISREG(st.st_mode));
    assert(st.st_size > 0 && st.st_size <= 192 * 1024 * 1024);
    const void *p = mmap(NULL, st.st_size, PROT_READ, MAP_PRIVATE, fd, 0);
    assert(p != MAP_FAILED && !close(fd));
    return (struct input){p, (size_t)st.st_size};
}

static void take(struct input *in, size_t count)
{
    assert(count <= in->bytes);
    in->data += count;
    in->bytes -= count;
}

static void inflate_match(struct input *in, const struct input *expected, bool envelope)
{
    const char tag[] = "aura_initramfs";
    size_t prefix = envelope ? sizeof(tag) - 1 + sizeof(uint32_t) : 0;
    unsigned int size = expected->bytes + prefix, consumed = 0;
    unsigned char *decoded = malloc(size);
    assert(decoded && in->bytes >= 18);
    /* The assembler already authenticated these bytes. Like Aura, let tinf find the member end. */
    assert(tinf_gzip_uncompress(decoded, &size, in->data, &consumed) == TINF_OK);
    assert(size == expected->bytes + prefix && consumed >= 18);
    take(in, consumed);
    if (envelope) {
        uint32_t declared;
        assert(!memcmp(decoded, tag, sizeof(tag) - 1));
        memcpy(&declared, decoded + sizeof(tag) - 1, sizeof(declared));
        assert(declared == expected->bytes);
    }
    assert(!memcmp(decoded + prefix, expected->data, expected->bytes));
    free(decoded);
}

int main(int argc, char **argv)
{
    assert(argc == 5);
    struct input stream = open_input(argv[1]), dt = open_input(argv[2]);
    struct input image = open_input(argv[3]), initrd = open_input(argv[4]);
    uint64_t runtime;
    assert(stream.bytes >= 0x820 && !memcmp(stream.data + 0x808, "AURALOAD", 8));
    memcpy(&runtime, stream.data + 0x818, sizeof(runtime));
    take(&stream, runtime);
    assert(stream.bytes >= dt.bytes && !memcmp(stream.data, dt.data, dt.bytes));
    assert(!fdt_check_full(stream.data, dt.bytes) && fdt_totalsize(stream.data) == dt.bytes);
    assert(!fdt_node_check_compatible(stream.data, 0, "apple,j716c"));
    assert(payload_profile_rank(stream.data, false) > 0);
    take(&stream, dt.bytes);
    inflate_match(&stream, &image, false);
    inflate_match(&stream, &initrd, true);
    assert(stream.bytes == RAM2_TAIL_BYTES && !memcmp(stream.data, RAM2_CONFIG_LINE, RAM2_LINE_BYTES));
    for (size_t i = RAM2_LINE_BYTES; i < stream.bytes; i++)
        assert(!stream.data[i]);
    puts("PASS exact J716c DT selection, two Aura tinf members, Image/collector bytes and config/end");
    return 0;
}
