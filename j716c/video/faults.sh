#!/bin/bash
# Makes the damaged and awkward clips for the fault test from the good ones. Small, on disk, a few seconds.
set -euo pipefail; cd "$(dirname "$0")"; mkdir -p faults; ulimit -f 65536; F="ffmpeg -nostdin -v error -y -threads 4"
bad() { $F -i clips/$1 -c copy -bsf:v "noise=amount='if(between(n,40,70),$3,0)'" faults/$2; }   # frames 40 to 70 get random wrong bytes
bad h264-1080p60.mp4 bad-h264.mp4 4000; bad hevc-1080p60.mp4 bad-hevc.mp4 4000; bad vp9-1080p60.webm bad-vp9.webm 3000; bad av1-1080p60.webm bad-av1.webm 3000
$F -i clips/h264-1080p60.mp4 -c copy -f mpegts work/x.ts; head -c $(($(stat -c %s work/x.ts) * 6 / 10 + 77)) work/x.ts >faults/cut-h264.ts; rm work/x.ts
head -c $(($(stat -c %s clips/vp9-1080p60.webm) * 6 / 10)) clips/vp9-1080p60.webm >faults/cut-vp9.webm
$F -i ../../system/followup/avdframes/fixtures/av1-grain.ivf -c copy faults/grain-av1.webm
[ -s faults/grain-1080p60.webm ] || ffmpeg -nostdin -v error -i clips/h264-1080p60.mp4 -t 2 -pix_fmt yuv420p -f yuv4mpegpipe - | aomenc --quiet --rt --cpu-used=9 --threads=12 --row-mt=1 --tile-columns=2 --end-usage=cbr \
  --target-bitrate=4000 --kf-max-dist=60 --lag-in-frames=0 --film-grain-test=1 --color-primaries=bt709 --transfer-characteristics=bt709 --matrix-coefficients=bt709 --webm -o faults/grain-1080p60.webm -   # large enough that Chromium would use the decoder
$F -f lavfi -i testsrc2=s=48x48:r=30:d=2 -pix_fmt yuv420p -c:v libx264 faults/tiny-h264.mp4
$F -f lavfi -i testsrc2=s=5120x2160:r=30:d=1 -pix_fmt yuv420p -c:v libx264 -preset ultrafast faults/wide-h264.mp4
ls -l faults
