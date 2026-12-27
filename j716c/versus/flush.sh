#!/bin/bash
# What does one safe 4 KiB save ask of the drive, and how long does each part take? Kernel's own block tracing, a private trace instance, 1 s. Root for the trace only.
set -u; F=scratch.bin; I=/sys/kernel/tracing/instances/eyesave
end() { sudo -n sh -c "echo 0 > $I/tracing_on; rmdir $I" 2>/dev/null; rm -f $F; }; trap end EXIT
./storbench seqwrite $F -m 64 -b 8192 >/dev/null; sleep 1
sudo -n mkdir $I && sudo -n sh -c "echo 8192 > $I/buffer_size_kb; echo 1 > $I/events/block/block_rq_issue/enable; echo 1 > $I/events/block/block_rq_complete/enable; echo 1 > $I/tracing_on"
taskset -c 13 ./storbench syncwrite $F -b 4 -s 1
sudo -n sh -c "echo 0 > $I/tracing_on; cat $I/trace" > flush.txt; grep -c block_rq flush.txt
