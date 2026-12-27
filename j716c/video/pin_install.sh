#!/bin/bash
# Records checksums of the files that apply.sh installs. Rerun after any reviewed change.
cd "$(dirname "$0")"; sha256sum install/[a-z]* fw/* va/* >install/SHA256SUMS; wc -l <install/SHA256SUMS
