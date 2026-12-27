#!/bin/bash
# The 4K test film: 4 real camera shots of 2 s (UVG, CC BY-NC, private use), every 4th frame of 120 = real motion at 30. And the same at 1080p.
set -e; cd "$(dirname "$(readlink -f "$0")")/../work"; U=/home/omarchy/Projects/eyelinux/parity/dist/media/uvg; rm -f uhd.yuv hd.yuv
for k in Bosphorus ReadySetGo ShakeNDry YachtRide; do
  ffmpeg -nostdin -v error -threads 8 -f hevc -i $U/${k}_3840x2160_120fps_420_8bit_HEVC_RAW.hevc -an -vf 'select=not(mod(n\,4)),format=yuv420p' -frames:v 60 -fps_mode passthrough -f rawvideo - >> uhd.yuv
done
ffmpeg -nostdin -v error -f rawvideo -pix_fmt yuv420p -s 3840x2160 -r 30 -i uhd.yuv -vf scale=1920:1080:flags=lanczos -f rawvideo hd.yuv; ls -l uhd.yuv hd.yuv
