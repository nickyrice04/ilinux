#!/bin/bash
# fit.sh next|today FOLDER: put the trial files into a system folder (the copy, or today's system). fit.sh out FOLDER removes them again.
set -euo pipefail; D=$(dirname "$(readlink -f "$0")"); R=${2%/}; L=$R/usr/local/lib/eyelinux-trial
case $1 in
  next) install -Dm755 $D/next/guard $L/guard; install -Dm644 $D/next/eyelinux-trial-guard.service $R/etc/systemd/system/eyelinux-trial-guard.service
    install -Dm644 $D/next/00-eyelinux-trial.conf $R/etc/modprobe.d/00-eyelinux-trial.conf; install -Dm644 $D/next/00-eyelinux-trial-system.conf $R/etc/systemd/system.conf.d/00-eyelinux-trial.conf
    # without a line for it in the mount table, systemd would offer the startup partition at /efi, writable
    mkdir -p $R/etc/systemd/system-generators $R/etc/systemd/system/sysinit.target.wants; ln -sfn /dev/null $R/etc/systemd/system-generators/systemd-gpt-auto-generator; ln -sf ../eyelinux-trial-guard.service $R/etc/systemd/system/sysinit.target.wants/; date -Is > $R/etc/eyelinux-trial ;;
  today) install -Dm755 $D/today/start $L/start; install -Dm644 $D/today/eyelinux-trial.service $R/etc/systemd/system/eyelinux-trial.service; mkdir -p $R/etc/systemd/system/sysinit.target.wants $R/var/lib/eyelinux-trial; ln -sf ../eyelinux-trial.service $R/etc/systemd/system/sysinit.target.wants/ ;;
  out) rm -f $L/{guard,start} $R/etc/systemd/system/{eyelinux-trial-guard,eyelinux-trial}.service $R/etc/systemd/system/{basic,sysinit}.target.wants/eyelinux-trial*.service $R/etc/modprobe.d/00-eyelinux-trial.conf $R/etc/systemd/system.conf.d/00-eyelinux-trial.conf $R/etc/eyelinux-trial $R/var/lib/eyelinux-trial/{once,source,last}; [ "$(readlink $R/etc/systemd/system-generators/systemd-gpt-auto-generator)" != /dev/null ] || rm $R/etc/systemd/system-generators/systemd-gpt-auto-generator; rmdir $L $R/var/lib/eyelinux-trial 2>/dev/null || true ;;
esac
