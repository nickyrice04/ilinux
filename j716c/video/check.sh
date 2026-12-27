#!/bin/bash
# Says what is installed and whether it is working. Changes nothing. Exit 1 if an installed part is damaged or not working.
source "$(dirname "$(readlink -f "$0")")/common.sh"; bad=0
try() { local f=$1; shift; timeout 20 ffmpeg -nostdin -v error "$@" -i clips/h264-1080p60.mp4 -an -frames:v 30 -vf "$f" -f md5 - 2>/dev/null || true; }
fault() { say "PROBLEM: $*"; bad=1; }
for part in decoder mpv chromium; do
  h=$(here); [ "$h" = no ] && { say "not installed"; continue; }
  while IFS=: read -r s t m p; do same "$s" "$t" || fault "$t is missing or changed"; done < <(mine)
  case $part in
    decoder) [ -n "$TREE" ] && continue
      systemctl is-enabled --quiet eyelinux-video.service || fault "it will not start with the laptop"
      if bound && [ -w /dev/video-dec0 ] && [ -w /dev/media-dec0 ]; then say "on. Idle state of its power switch: $(cat $DEV/power/runtime_status)"; else fault "off: $(journalctl -q -b -o cat -u eyelinux-video 2>/dev/null | tail -n 1). Video plays in software"; fi
      n=$(journalctl -q -k -b -o cat -p warning 2>/dev/null | grep -c 'avd 2309080000.avd: ' || true); [ "$n" = 0 ] || say "$n warnings from the decoder in this start: journalctl -k -b -g 2309080000.avd" ;;
    mpv) cmp -s install/mpv.conf "$MPVC" || say "$MPVC is not the installed one, so your own settings decide"
      [ -n "$TREE" ] && continue
      [ "$(command -v mpv)" = /usr/local/bin/mpv ] || fault "another mpv comes first: $(command -v mpv)"
      [ -e /dev/video-dec0 ] || { say "installed, but the decoder is off"; continue; }
      a=$(try format=nv12); b=$(LIBVA_DRIVERS_PATH=$OWN/dri LIBVA_DRIVER_NAME=eyelinux LIBVA_V4L2_REQUEST_MEDIA_PATH=/dev/media-dec0 V4L2R_NO_ENCODE=1 V4L2R_NO_CONVERT=1 \
        try hwdownload,format=nv12 -hwaccel vaapi -hwaccel_device /dev/dri/renderD128 -hwaccel_output_format vaapi)
      if [ -n "$a" ] && [ "$a" = "$b" ]; then say "installed. 30 frames decoded in hardware just now, same as in software"; else fault "a test clip did not decode correctly in hardware"; fi ;;
    chromium) f=$(install/chromium-flags status); [ -d /var/lib/pacman/local/chromium-159.0.8154.112-1 ] || say "Chromium was updated, so it plays in software until the new version has been checked"
      say "installed, settings are $f" ;;
  esac
done
exit $bad
