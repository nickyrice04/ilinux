#!/bin/sh
# SPDX-License-Identifier: MIT
# Check every device-readiness file against MANIFEST.sha256 (bundle or install).
set -eu
cd "$(dirname "$(readlink -f "$0")")"
sha256sum --strict -c MANIFEST.sha256
