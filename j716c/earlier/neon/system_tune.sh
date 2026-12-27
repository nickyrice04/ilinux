#!/usr/bin/env bash
# Safe, reversible system optimization script for M5 Max (J716c) Linux (Omarchy).
# Default mode is --check (read-only audit). Pass --apply or --revert explicitly.
#
# Addresses four OS-level blindspots observed during Astra's benchmarking:
#   1. localsearch-3 (Tracker) burning 61% CPU indexing ~/Projects/eyelinux & ~/eyelinux
#   2. Apple ANS2 NVMe running `kyber` (nr_requests=126) instead of `none`/`mq-deadline`
#   3. Dirty-page writeback thresholds (64/256 MiB vs Omarchy ANS2 lead 8/64 MiB)
#   4. Orphaned vm.swappiness=150 with 0 B swap configured
set -euo pipefail

MODE="${1:---check}"

check_state() {
    echo "=== [1] Background Indexer (localsearch-3) ==="
    ps -eo pid,pcpu,etime,comm | grep -E 'localsearch|tracker' || echo "  (not active right now)"
    for d in "$HOME/Projects/eyelinux" "$HOME/eyelinux"; do
        if [[ -d "$d" ]]; then
            [[ -f "$d/.nomedia" ]] && echo "  $d/.nomedia: PRESENT" || echo "  $d/.nomedia: MISSING (indexed!)"
        fi
    done

    echo "=== [2] Apple ANS2 NVMe Queues ==="
    for q in /sys/block/nvme0n*/queue; do
        dev=$(basename "$(dirname "$q")")
        printf "  %s: scheduler=%s | nr_requests=%s | read_ahead_kb=%s\n" \
            "$dev" "$(cat "$q/scheduler")" "$(cat "$q/nr_requests")" "$(cat "$q/read_ahead_kb")"
    done

    echo "=== [3] VM Dirty Thresholds & Swappiness ==="
    printf "  dirty_background_bytes=%s | dirty_bytes=%s | swappiness=%s | swap=%s\n" \
        "$(cat /proc/sys/vm/dirty_background_bytes)" \
        "$(cat /proc/sys/vm/dirty_bytes)" \
        "$(cat /proc/sys/vm/swappiness)" \
        "$(swapon --show --noheadings | wc -l) active devices"

    echo "=== [4] Btrfs Mount Options (Home) ==="
    findmnt -n -o FSTYPE,OPTIONS --target "$HOME"
}

apply_user_only() {
    echo "[user] Creating .nomedia markers to stop localsearch-3 from indexing benchmark/model trees..."
    for d in "$HOME/Projects/eyelinux" "$HOME/eyelinux"; do
        if [[ -d "$d" && ! -f "$d/.nomedia" ]]; then
            touch "$d/.nomedia"
            echo "  Created $d/.nomedia"
        fi
    done
    echo "[user] Done (zero root required, zero impact on Astra's pinned checksums)."
}

apply_root() {
    if [[ $EUID -ne 0 ]]; then
        echo "Root-level NVMe/VM tuning requires sudo: sudo $0 --apply-root" >&2
        exit 1
    fi
    echo "[root] Switching Apple ANS2 NVMe queues to mq-deadline (nr_requests=1024)..."
    for q in /sys/block/nvme0n*/queue; do
        echo mq-deadline > "$q/scheduler"
        echo 1024 > "$q/nr_requests"
    done
    echo "[root] Applying Omarchy ANS2 dirty-page thresholds (8 MiB / 64 MiB)..."
    sysctl -w vm.dirty_background_bytes=8388608 >/dev/null
    sysctl -w vm.dirty_bytes=67108864 >/dev/null
    if [[ $(swapon --show --noheadings | wc -l) -eq 0 ]]; then
        sysctl -w vm.swappiness=10 >/dev/null
    fi
    echo "[root] Applied! Verify with: $0 --check"
}

revert_root() {
    if [[ $EUID -ne 0 ]]; then
        echo "Reverting NVMe/VM tuning requires sudo: sudo $0 --revert-root" >&2
        exit 1
    fi
    echo "[root] Restoring stock kyber (nr_requests=126) & 64/256 MiB dirty thresholds..."
    for q in /sys/block/nvme0n*/queue; do
        echo kyber > "$q/scheduler"
        echo 126 > "$q/nr_requests"
    done
    sysctl -w vm.dirty_background_bytes=67108864 >/dev/null
    sysctl -w vm.dirty_bytes=268435456 >/dev/null
    sysctl -w vm.swappiness=150 >/dev/null
    echo "[root] Restored."
}

case "$MODE" in
    --check) check_state ;;
    --apply-user) apply_user_only ;;
    --apply-root) apply_root ;;
    --revert-root) revert_root ;;
    *)
        echo "Usage: $0 [--check | --apply-user | --apply-root | --revert-root]" >&2
        exit 2
        ;;
esac
