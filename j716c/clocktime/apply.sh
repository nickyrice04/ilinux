#!/bin/bash
# Installs the startup clock fix. Undo: ./undo.sh
set -eEu; cd "$(dirname "$(readlink -f "$0")")"
./test.sh
sudo install -m 755 eyelinux-time /usr/local/lib/eyelinux-time
sudo install -m 644 eyelinux-time.service /etc/systemd/system/eyelinux-time.service
sudo systemctl daemon-reload; sudo systemctl enable --now eyelinux-time.service
./check.sh
