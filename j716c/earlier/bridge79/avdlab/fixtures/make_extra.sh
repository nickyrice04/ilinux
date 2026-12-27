#!/bin/bash
# SPDX-License-Identifier: MIT
# Extra AVD fixtures in the webapps pattern (summit/webapps/fixtures/make_fixtures.sh): 256x144, 30 fps,
# 60 frames, frame index in the top row of blocks, BT.709 limited range, one thread, bitexact, key frame
# every 30 frames, no B-frames or alt-ref, so each packet is one shown frame in presentation order.
#
#   clip-hevc.hevc      HEVC Main 8-bit (libx265, pools=none: deterministic)
#   clip-h264hi10.264   H.264 High 10 (libx264), Annex B with AUDs
#   clip-vp9p2.ivf      VP9 profile 2 (10-bit, libvpx-vp9)
#   clip-av1-10.ivf     AV1 Main 10-bit (aomenc)
#   clip-vp8.ivf        VP8 (libvpx): software-only codec for the fallback route
#   clip-mpeg2.m2v      MPEG-2 video (FFmpeg native): software-only codec for the fallback route
#
# Staged set (make_extra.sh OUTDIR staged; not generated yet, see avd.py PENDING_FIXTURES):
#   clip-h264-bframes.mp4  H.264 with 3 B-frames and pyramid in MP4 (reordering, edit list, seeks)
#   clip-hevc-bframes.mp4  HEVC with a 4-frame B-pyramid in MP4
#   clip-crop-h264.264     250x142 shown, 256x144 coded (H.264 frame cropping)
#   clip-crop-hevc.hevc    250x142 shown (HEVC conformance window)
#   clip-hdr-vp9p2.webm    VP9 profile 2 tagged BT.2020 / PQ / BT.2020 NCL in the WebM Colour element
#   clip-hdr-av1.ivf       AV1 10-bit with BT.2020 / PQ / BT.2020 NCL in the sequence header
# The HDR clips carry tags only (the pixels are the BT.709 pattern): no tool here writes mastering-display
# or content-light metadata (no mkvtoolnix; FFmpeg's CLI cannot attach it for these encoders).
#
# The AV1, VP9 and H.264 8-bit clips are copied byte for byte from summit/webapps/fixtures
# (avd.py fixtures checks them against its SHA256SUMS). Usage: make_extra.sh OUTDIR [staged].
#
# Encoding is a substantial run: it needs a slot granted by the owner and AVDLAB_ALLOW_RUN=1. Every tool
# runs niced, on one thread, with an explicit frame count and shell limits on address space, CPU time and
# file size.
# No generated HEVC Main 10 clip: the installed x265 4.3 (library and CLI) is an 8-bit-only build, and
# FFmpeg silently converts a 10-bit input to 8-bit for it. HEVC Main 10 comes from the public JCT-VC
# conformance vector in ../vectors (lab/vectors.py).
set -euo pipefail
OUT=${1:?usage: make_extra.sh OUTDIR [staged]}
SET=${2:-base}
if [ "${AVDLAB_ALLOW_RUN:-}" != 1 ]; then
	echo "make_extra.sh encodes video: run it only in a granted slot, with AVDLAB_ALLOW_RUN=1" >&2
	exit 2
fi
ulimit -c 0
ulimit -v $((1536 * 1024))     # KiB of address space per process
ulimit -t 300                  # CPU seconds per process
ulimit -f $((64 * 1024))       # KiB per written file
mkdir -p "$OUT"
N="nice -n 19"
W=256 H=144 R=30 D=2
bit='255*gt(bitand(N,pow(2,floor(X/32))),0)'
pat() {
	echo "if(lt(X,64),$1,if(lt(X,128),$2,if(lt(X,192),$3,255)))"
}
r="if(lt(Y,64),$bit,if(lt(Y,80),128,$(pat 255 0 0)))"
g="if(lt(Y,64),$bit,if(lt(Y,80),128,$(pat 0 255 0)))"
b="if(lt(Y,64),$bit,if(lt(Y,80),128,$(pat 0 0 255)))"
SRC="color=c=black:s=${W}x${H}:r=$R:d=$D,format=gbrp,geq=r='$r':g='$g':b='$b',scale=out_color_matrix=bt709:out_range=tv,format=yuv420p"
SRC10="$SRC,format=yuv420p10le"
FF="$N /usr/bin/ffmpeg -hide_banner -loglevel error -nostdin -y"
TAGS="-colorspace bt709 -color_primaries bt709 -color_trc bt709 -color_range tv -threads 1"
BX="-fflags +bitexact -flags:v +bitexact -map_metadata -1"
X265="pools=none:frame-threads=1:lookahead-threads=0:bframes=0:keyint=30:min-keyint=30:scenecut=0:open-gop=0"
X265="$X265:info=0:aud=1:repeat-headers=1:log-level=error"

HDR="-colorspace bt2020nc -color_primaries bt2020 -color_trc smpte2084 -color_range tv -threads 1"
CROP="$SRC,crop=250:142:0:0"

if [ "$SET" = staged ]; then
	$FF -f lavfi -i "$SRC" $TAGS -frames:v 60 -c:v libx264 -preset medium -crf 23 -g 30 -keyint_min 30 \
		-sc_threshold 0 -bf 3 -b_strategy 0 -x264-params b-pyramid=normal $BX -f mp4 "$OUT/clip-h264-bframes.mp4"
	$FF -f lavfi -i "$SRC" $TAGS -frames:v 60 -c:v libx265 -preset medium -crf 28 \
		-x265-params "${X265/bframes=0/bframes=4:b-pyramid=1}" -tag:v hvc1 $BX -f mp4 "$OUT/clip-hevc-bframes.mp4"
	$FF -f lavfi -i "$CROP" $TAGS -frames:v 60 -c:v libx264 -preset medium -crf 23 -g 30 -keyint_min 30 \
		-sc_threshold 0 -bf 0 -x264-params aud=1 $BX -f h264 "$OUT/clip-crop-h264.264"
	$FF -f lavfi -i "$CROP" $TAGS -frames:v 60 -c:v libx265 -preset medium -crf 28 -x265-params "$X265" $BX \
		-f hevc "$OUT/clip-crop-hevc.hevc"
	$FF -f lavfi -i "$SRC10" $HDR -frames:v 60 -c:v libvpx-vp9 -profile:v 2 -b:v 0 -crf 30 -g 30 -keyint_min 30 \
		-row-mt 0 -tile-columns 0 -frame-parallel 0 -auto-alt-ref 0 -lag-in-frames 0 -deadline good -cpu-used 4 \
		$BX -f webm "$OUT/clip-hdr-vp9p2.webm"
	$FF -f lavfi -i "$SRC10" -frames:v 60 -f yuv4mpegpipe -strict -1 - |
		$N /usr/bin/aomenc --passes=1 --ivf --threads=1 --cpu-used=8 --end-usage=q --cq-level=40 --kf-min-dist=30 \
			--kf-max-dist=30 --lag-in-frames=0 --auto-alt-ref=0 --tile-columns=0 --tile-rows=0 --profile=0 \
			--bit-depth=10 --input-bit-depth=10 --limit=60 --color-primaries=bt2020 \
			--transfer-characteristics=smpte2084 --matrix-coefficients=bt2020ncl -o "$OUT/clip-hdr-av1.ivf" - 2>/dev/null
	ls -l "$OUT" | awk 'NR > 1 {print $5, $NF}'
	exit 0
fi

$FF -f lavfi -i "$SRC" $TAGS -c:v libx265 -preset medium -crf 28 -x265-params "$X265" $BX -f hevc \
	"$OUT/clip-hevc.hevc"
$FF -f lavfi -i "$SRC10" $TAGS -c:v libx264 -profile:v high10 -preset medium -crf 23 -g 30 -keyint_min 30 \
	-sc_threshold 0 -bf 0 -x264-params aud=1 $BX -f h264 "$OUT/clip-h264hi10.264"
$FF -f lavfi -i "$SRC10" $TAGS -c:v libvpx-vp9 -profile:v 2 -b:v 0 -crf 30 -g 30 -keyint_min 30 -row-mt 0 \
	-tile-columns 0 -frame-parallel 0 -auto-alt-ref 0 -lag-in-frames 0 -deadline good -cpu-used 4 $BX -f ivf \
	"$OUT/clip-vp9p2.ivf"
$FF -f lavfi -i "$SRC10" -f yuv4mpegpipe -strict -1 - |
	$N /usr/bin/aomenc --passes=1 --ivf --threads=1 --cpu-used=8 --end-usage=q --cq-level=40 --kf-min-dist=30 \
		--kf-max-dist=30 --lag-in-frames=0 --auto-alt-ref=0 --tile-columns=0 --tile-rows=0 --profile=0 \
		--bit-depth=10 --input-bit-depth=10 --color-primaries=bt709 --transfer-characteristics=bt709 \
		--matrix-coefficients=bt709 -o "$OUT/clip-av1-10.ivf" - 2>/dev/null
$FF -f lavfi -i "$SRC" $TAGS -c:v libvpx -b:v 0 -crf 30 -g 30 -keyint_min 30 -auto-alt-ref 0 -lag-in-frames 0 \
	-deadline good -cpu-used 4 $BX -f ivf "$OUT/clip-vp8.ivf"
$FF -f lavfi -i "$SRC" $TAGS -c:v mpeg2video -q:v 4 -g 30 -bf 0 $BX -f mpeg2video "$OUT/clip-mpeg2.m2v"
ls -l "$OUT" | awk 'NR > 1 {print $5, $NF}'
