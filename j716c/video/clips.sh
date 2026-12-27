#!/bin/bash
# Makes the test clips from a stock wallpaper that pans under light noise. Disk only, capped, about two minutes.
# Run: flock ../lab.lock systemd-run --user --scope -q -p MemoryMax=6G -p MemorySwapMax=0 -p TasksMax=256 ./clips.sh
set -euo pipefail; cd "$(dirname "$0")"; ulimit -f 65536   # 64 MiB per file
IMG=/usr/share/omarchy/themes/gruvbox/backgrounds/1-the-backwater.jpg; F="ffmpeg -nostdin -v error -y"
src() { # width height fps seconds pixfmt
  echo "-loop 1 -framerate $3 -t $4 -i $IMG -vf scale=$(($1*5/4)):-2:flags=bicubic,crop=$1:$2:x='(iw-ow)/2*(1+sin(n/40))':y='(ih-oh)/2*(1+cos(n/55))',noise=alls=5:allf=t,format=$5"; }
C="-color_range tv -colorspace bt709 -color_primaries bt709 -color_trc bt709"
[ -s clips/h264-1080p60.mp4 ] || $F $(src 1920 1080 60 3 yuv420p) $C -c:v libx264 -preset medium -b:v 9M -maxrate 12M -bufsize 12M -g 90 clips/h264-1080p60.mp4
[ -s clips/h264-1080p30.mp4 ] || $F $(src 1920 1080 30 3 yuv420p) $C -c:v libx264 -preset medium -b:v 5M -maxrate 7M -bufsize 7M -g 90 clips/h264-1080p30.mp4
[ -s clips/h264-2160p60.mp4 ] || $F $(src 3840 2160 60 3 yuv420p) $C -c:v libx264 -preset fast -b:v 45M -maxrate 60M -bufsize 60M -g 90 clips/h264-2160p60.mp4
[ -s clips/hevc-2160p60.mp4 ] || $F $(src 3840 2160 60 3 yuv420p) $C -c:v libx265 -preset superfast -tag:v hvc1 -x265-params log-level=error:bitrate=30000:vbv-maxrate=40000:vbv-bufsize=40000:keyint=90 clips/hevc-2160p60.mp4
[ -s clips/hevc10-1080p60.mp4 ] || $F $(src 1920 1080 60 2 yuv420p10le) $C -c:v libx265 -preset superfast -tag:v hvc1 -x265-params log-level=error:bitrate=7000:keyint=90 clips/hevc10-1080p60.mp4
[ -s clips/hevc-1080p60.mp4 ] || $F $(src 1920 1080 60 3 yuv420p) $C -c:v libx265 -preset superfast -tag:v hvc1 -x265-params log-level=error:bitrate=7000:keyint=90 clips/hevc-1080p60.mp4
vp9="-c:v libvpx-vp9 -deadline realtime -cpu-used 7 -row-mt 1 -threads 12 -g 90"
[ -s clips/vp9-2160p60.webm ] || $F $(src 3840 2160 60 3 yuv420p) $C $vp9 -tile-columns 4 -b:v 24M -minrate 24M -maxrate 24M -bufsize 24M -qmax 60 clips/vp9-2160p60.webm
[ -s clips/vp9-1080p60.webm ] || $F $(src 1920 1080 60 3 yuv420p) $C $vp9 -tile-columns 2 -b:v 5M -minrate 5M -maxrate 5M -bufsize 5M -qmax 60 clips/vp9-1080p60.webm
[ -s clips/vp9p2-1080p60.webm ] || $F $(src 1920 1080 60 2 yuv420p10le) $C $vp9 -profile:v 2 -tile-columns 2 -b:v 5M -minrate 5M -maxrate 5M -bufsize 5M -qmax 60 clips/vp9p2-1080p60.webm
av1() { # out w h bits kbit tilecols seconds
  $F $(src $2 $3 60 $7 $([ $4 = 10 ] && echo yuv420p10le || echo yuv420p)) $C -strict -1 -f yuv4mpegpipe - | aomenc --quiet --rt --cpu-used=9 --threads=12 --row-mt=1 \
    --tile-columns=$6 --bit-depth=$4 $([ $4 = 10 ] && echo --input-bit-depth=10) --end-usage=cbr --target-bitrate=$5 --kf-max-dist=90 --lag-in-frames=0 --color-primaries=bt709 --transfer-characteristics=bt709 \
    --matrix-coefficients=bt709 --webm -o clips/$1 -; }
[ -s clips/av1-2160p60.webm ] || av1 av1-2160p60.webm 3840 2160 8 18000 3 3
[ -s clips/av1-1080p60.webm ] || av1 av1-1080p60.webm 1920 1080 8 4000 2 3
[ -s clips/av1p10-1080p60.webm ] || av1 av1p10-1080p60.webm 1920 1080 10 4000 2 2
mkdir -p panel; for c in vp9-2160p60 av1-1080p60; do [ -s panel/$c.webm ] || $F -stream_loop 2 -i clips/$c.webm -c copy panel/$c.webm; done   # three times in a row, for live-panel.sh
ls -la clips panel
