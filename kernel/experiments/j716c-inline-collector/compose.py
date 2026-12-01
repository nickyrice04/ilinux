#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Bind the frozen RAM collector and original visible evidence additions."""

import argparse
import hashlib
from pathlib import Path


SOURCE_SHA256 = '53b75d25c01b03a1c92832df91c51b875f03616847cbc674cce1c539cc729761'
EDITS = (
    ('static int simulate_stall;', 'static cpu_set_t passed_cpus;\nstatic int simulate_stall;'),
    ('    if (sched_getaffinity(0,sizeof(allowed),&allowed)) return 1;',
     '    CPU_ZERO(&passed_cpus);\n    if (sched_getaffinity(0,sizeof(allowed),&allowed)) return 1;'),
    ('        if(ok)observed.passed++;', '        if(ok) { observed.passed++; CPU_SET(w->cpu,&passed_cpus); }'),
    ('int main(int argc,char **argv) {', '#include "evidence.h"\n\nint main(int argc,char **argv) {'),
    ('    if(getpid()!=1)', '    if(argc==2 && !strcmp(argv[1],"--selftest-evidence"))return j716c_selftest();\n'
     '    if(getpid()!=1)'),
    ('    int vm=cmdline_has("ilinux31ah.vmcontrol=1");', '    int vm=cmdline_has("ilinux-j716c-ram1.vmcontrol=1");'),
    ('    if(native)gadget_log();', '    j716c_begin(native);'),
    ('    memory_smoke();\n    frequency_inventory();', '    memory_smoke();\n    frequency_inventory();\n    j716c_observe(native);'),
    ('        if(tick%5==0)camera_summary(tick);',
     '        if(tick%5==0) { camera_summary(tick); j716c_summary(native,tick,0); }'),
    ('    phase_marker("COLLECTION_COMPLETE_NO_REBOOT");',
     '    phase_marker("COLLECTION_COMPLETE_NO_REBOOT");\n    j716c_observe(native);\n    j716c_summary(native,60,1);'),
)


def compose(data):
    if hashlib.sha256(data).hexdigest() != SOURCE_SHA256:
        raise ValueError('Frozen collector hash mismatch')
    source = data.decode('ascii')
    start = source.index('static int put(const char *path,const char *value) {')
    stop = source.index('static void phase_marker(const char *message) {', start)
    source = source[:start] + source[stop:]
    for old, new in EDITS:
        if source.count(old) != 1:
            raise ValueError(f'Expected one source anchor for {old!r}')
        source = source.replace(old, new, 1)
    return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    text = compose(args.source.read_bytes())
    with args.output.open('x', encoding='ascii') as stream:
        stream.write(text)


if __name__ == '__main__':
    main()
