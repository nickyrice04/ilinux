#!/bin/bash
# series.sh LABEL "BUSY ARGS" POLICIES...: each POLICIES list is one hold of the lock, so other workers get their turn in between.
cd "$(dirname "$0")"; l=$1; a=$2; shift 2; for p; do ./hold.sh "$l" $a --policy "$p" 2>&1 | grep -vE '^mak|^$|Terminated$|Assembler|/ccg|for reading'; sleep 2; done; echo "series $l done"
