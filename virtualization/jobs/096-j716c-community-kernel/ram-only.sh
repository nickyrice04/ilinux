#!/bin/bash
# SPDX-License-Identifier: MIT
# Called in job 096's network-isolated VM after qualification of the base config.
set -euo pipefail
out=$1
# The matched kernel has optional devices as modules. With MODULES disabled,
# olddefconfig would otherwise promote many of them to built-in drivers.
sed -i -E 's/^(CONFIG_[A-Za-z0-9_]+)=m$/# \1 is not set/' .config
scripts/config -e EXPERT -d BLOCK -d MODULES -d DEVMEM -e IKCONFIG -e IKCONFIG_PROC
make LLVM=1 LOCALVERSION= olddefconfig >> "$out/olddefconfig.log"
check_ram_config() {
    for option in ARM64_16K_PAGES SMP BLK_DEV_INITRD RD_GZIP PROC_FS SYSFS DEVTMPFS TMPFS IKCONFIG; do
        grep -qx "CONFIG_${option}=y" .config || { echo "Required $option"; return 1; }
    done
    for option in BLOCK NVME_APPLE BLK_DEV_NVME NVME_CORE VIRTIO_BLK USB_STORAGE MODULES DEVMEM; do
        if grep -Eq "^CONFIG_${option}=(y|m)$" .config; then
            echo "Unexpected $option"
            return 1
        fi
    done
}
check_ram_config
cp .config "$out/kernel.config"
make -j8 LLVM=1 LOCALVERSION= Image > "$out/make.log" 2>&1
cp arch/arm64/boot/Image "$out/Image"
scripts/extract-ikconfig "$out/Image" > "$out/embedded.config"
cmp .config "$out/embedded.config"
if grep -Eq '[[:space:]](apple_nvme_probe|nvme_probe|register_blkdev|add_disk|device_add_disk)$' System.map; then
    echo 'Unexpected block entry point in linked Image'
    exit 1
fi
make -s LLVM=1 LOCALVERSION= kernelrelease > "$out/kernelrelease.txt"
sha256sum "$out/Image" "$out/kernel.config" > "$out/artifacts.sha256"
printf '{"status":"PASS","embedded_config_exact":true,"block_layer":false,"modules":false,"native_run":false}\n' > "$out/artifact-validation.json"
