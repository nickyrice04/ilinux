#!/bin/bash
# Removes the startup clock fix. The time itself is left alone.
sudo systemctl disable eyelinux-time.service 2> /dev/null
sudo rm -f /etc/systemd/system/eyelinux-time.service /usr/local/lib/eyelinux-time
sudo systemctl daemon-reload; echo "removed"
