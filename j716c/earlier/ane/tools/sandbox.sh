#!/bin/bash
# Run a command with no accelerator node, no network, no sysfs, a private /tmp,
# read-only root and only summit/ane/work and summit/ane/evidence writable.
# Bounded to CPUs 9-11 at nice 19. Usage: sandbox.sh CMD [ARGS...]
A=$(cd "$(dirname "$0")/.." && pwd)
mkdir -p "$A/work" "$A/evidence"
exec nice -n 19 taskset -c 9-11 bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --tmpfs /sys \
  --bind "$A/work" "$A/work" --bind "$A/evidence" "$A/evidence" \
  --unshare-net --unshare-pid --unshare-ipc --die-with-parent --new-session \
  --setenv GOTOOLCHAIN local --setenv GOFLAGS -mod=mod --setenv GOPROXY off \
  --setenv GOCACHE "$A/work/.gocache" --setenv GOPATH "$A/work/.gopath" --setenv GOMAXPROCS 3 \
  --setenv PATH "$A/toolchains/go/bin:/usr/bin" "$@"
