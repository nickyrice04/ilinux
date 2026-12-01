/* SPDX-License-Identifier: MIT */
#ifndef ILINUX_RAM2_CONFIG_H
#define ILINUX_RAM2_CONFIG_H

#define RAM2_CONFIG_LINE "chosen.bootargs=console=tty0 earlycon keep_bootcon rdinit=/init ro loglevel=4 panic=0\n"
enum { RAM2_LINE_BYTES = sizeof(RAM2_CONFIG_LINE) - 1, RAM2_TAIL_BYTES = RAM2_LINE_BYTES + 64 };

struct ram2_config {
    /* check_var retains a pointer to this storage for kboot_prepare_dt. */
    unsigned char line[RAM2_LINE_BYTES + 1];
    bool accepted;
};

static inline bool ram2_parse_config(struct ram2_config *config, const unsigned char *input,
                                     size_t extent, bool (*parse)(unsigned char **))
{
    if (config->accepted || extent != RAM2_TAIL_BYTES ||
        memcmp(input, RAM2_CONFIG_LINE, RAM2_LINE_BYTES))
        return false;
    for (size_t i = RAM2_LINE_BYTES; i < extent; i++)
        if (input[i])
            return false;
    memcpy(config->line, input, RAM2_LINE_BYTES);
    config->line[RAM2_LINE_BYTES] = 0;
    unsigned char *cursor = config->line;
    config->accepted = parse(&cursor) && cursor == config->line + RAM2_LINE_BYTES;
    return config->accepted;
}
#endif
