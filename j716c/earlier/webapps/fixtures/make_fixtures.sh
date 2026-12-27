#!/bin/bash
# SPDX-License-Identifier: MIT
# Build the synthetic video fixtures: 256x144, 30 fps, 60 frames (2 s), no audio.
#
# Every frame is generated from its own index N, so pages can check pixels:
#   rows   0-63   8 blocks of 32 px, block k white when bit k of N is set (k=0 left)
#   rows  64-79   mid grey 128
#   rows 80-143   4 patches of 64 px: red, green, blue, white
# Encoded with BT.709 limited range, one thread, -bitexact, fixed key frames
# every 30 frames, no B-frames, alt-ref or lag, so each packet is one shown
# frame in presentation order.
#
# Outputs (committed, so the trials never need an encoder):
#   clip-vp9.webm clip-vp9.ivf    libvpx-vp9 (ffmpeg)
#   clip-av1.webm clip-av1.ivf    libaom (aomenc), remuxed to WebM by ffmpeg
#   clip-h264.mp4 clip-h264.264   libx264 baseline, Annex B with AUDs
#   clip-h264-frag.mp4            the same stream as fragmented MP4 (for MediaSource)
#   chunks.js                     encoded packets for the WebCodecs page (mkchunks.py)
#   clips.js                      MSE-ready clips as base64 for the video page (mkclips.py)
#   SHA256SUMS
# Usage: make_fixtures.sh [OUTDIR]   (default: this directory). Runs niced; a few seconds.
set -euo pipefail
HERE=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
OUT=${1:-$HERE}
mkdir -p "$OUT"
N="nice -n 19"
W=256 H=144 R=30 D=2
bit='255*gt(bitand(N,pow(2,floor(X/32))),0)'
pat() { # value for the patch row: red green blue white
	echo "if(lt(X,64),$1,if(lt(X,128),$2,if(lt(X,192),$3,255)))"
}
r="if(lt(Y,64),$bit,if(lt(Y,80),128,$(pat 255 0 0)))"
g="if(lt(Y,64),$bit,if(lt(Y,80),128,$(pat 0 255 0)))"
b="if(lt(Y,64),$bit,if(lt(Y,80),128,$(pat 0 0 255)))"
SRC="color=c=black:s=${W}x${H}:r=$R:d=$D,format=gbrp,geq=r='$r':g='$g':b='$b',scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
FF="$N ffmpeg -hide_banner -loglevel error -nostdin -y"
TAGS="-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv"
BX="-fflags +bitexact -flags:v +bitexact -map_metadata -1"

# VP9
$FF -f lavfi -i "$SRC" $TAGS -c:v libvpx-vp9 -b:v 0 -crf 30 -g 30 -keyint_min 30 -threads 1 -row-mt 0 \
	-tile-columns 0 -frame-parallel 0 -auto-alt-ref 0 -lag-in-frames 0 -deadline good -cpu-used 4 \
	$BX -f ivf "$OUT/clip-vp9.ivf"
$FF -i "$OUT/clip-vp9.ivf" -c copy $TAGS $BX "$OUT/clip-vp9.webm"

# AV1 (aomenc reads y4m from ffmpeg)
$FF -f lavfi -i "$SRC" -f yuv4mpegpipe -strict -1 - |
	$N aomenc --passes=1 --ivf --threads=1 --cpu-used=8 --end-usage=q --cq-level=40 --kf-min-dist=30 \
		--kf-max-dist=30 --lag-in-frames=0 --auto-alt-ref=0 --tile-columns=0 --tile-rows=0 \
		--color-primaries=bt709 --transfer-characteristics=bt709 --matrix-coefficients=bt709 \
		-o "$OUT/clip-av1.ivf" - 2>/dev/null
$FF -i "$OUT/clip-av1.ivf" -c copy $TAGS $BX "$OUT/clip-av1.webm"

# H.264 baseline, Annex B with access unit delimiters, then MP4
$FF -f lavfi -i "$SRC" $TAGS -c:v libx264 -profile:v baseline -level 3.0 -preset medium -crf 23 \
	-g 30 -keyint_min 30 -sc_threshold 0 -bf 0 -threads 1 -x264-params aud=1 $BX -f h264 "$OUT/clip-h264.264"
$FF -r $R -i "$OUT/clip-h264.264" -c copy $TAGS $BX -movflags +faststart "$OUT/clip-h264.mp4"
$FF -r $R -i "$OUT/clip-h264.264" -c copy $TAGS $BX -movflags +frag_keyframe+empty_moov+default_base_moof \
	"$OUT/clip-h264-frag.mp4"

$N python3 -I -B "$HERE/mkchunks.py" "$OUT" >"$OUT/chunks.js"
$N python3 -I -B "$HERE/mkclips.py" "$OUT" >"$OUT/clips.js"
(cd "$OUT" && sha256sum clip-vp9.webm clip-vp9.ivf clip-av1.webm clip-av1.ivf clip-h264.mp4 clip-h264.264 \
	clip-h264-frag.mp4 chunks.js clips.js >SHA256SUMS)
ls -l "$OUT" | awk 'NR > 1 {print $5, $NF}'
