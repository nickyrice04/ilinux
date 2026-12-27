#!/bin/bash
# Local, out-of-tree only. Install nothing into a system library directory.
set -euo pipefail
umask 077
project=$(cd "$(dirname "$0")" && pwd)
dir=$(cat "$project/folder")
rev=b35605ace3ddf7c1a5d67a2eb553f034aef41d55
[[ $dir == "$HOME"/eyelinux/build/night/cpu-encoder.* && -d $dir/upstream/.git ]]
cd "$dir"
test "$(git -C upstream rev-parse HEAD)" = "$rev"
test -z "$(git -C upstream status --porcelain)"
cmp /usr/include/x264.h upstream/x264.h
printf '%s  %s\n' b78e5df2d38623df922ba7425d93451902d4dfa084712b669cd95b48cebe5cb3 /usr/include/x264_config.h |sha256sum -c --status -
target=$1
opts=()
more=''
flags='-O3 -mcpu=native -fno-semantic-interposition -fno-plt -fstack-protector-strong -fstack-clash-protection -D_FORTIFY_SOURCE=3 -Wformat -Werror=format-security -mbranch-protection=standard'
ldflags='-Wl,-z,relro,-z,now,-z,noexecstack -Wl,--as-needed'
case $target in
  native) ;;
  lto) opts+=(--enable-lto) ;;
  vec) more=-ftree-vectorize ;;
  vec-lto) opts+=(--enable-lto);more=-ftree-vectorize ;;
  pgo|pgo-vec)
     test -d train/profiles
     test -f train/complete
     more="-fprofile-use=$dir/train/profiles -fprofile-correction -fprofile-prefix-path=$dir/$target -Werror=missing-profile"
     if [[ $target = pgo-vec ]]; then more+=' -ftree-vectorize'; fi
     ;;
  train)
     more="-fprofile-generate=$dir/train/profiles -fprofile-prefix-path=$dir/train -fprofile-update=atomic"
     ldflags+=' -fprofile-generate'
     ;;
  *) exit 10;;
esac
mkdir -m 700 "$target"
cd "$target"
if [[ $target = train ]]; then mkdir profiles; fi
{
    CFLAGS="$flags" LDFLAGS="$ldflags" ../upstream/configure --disable-cli --enable-shared --enable-pic --prefix="$dir/$target/private" "${opts[@]}" > features.txt
    # Reuse the actual package's generated public ABI and revision header. The
    # shallow tree has no revision count. Check every non-version setting first.
    diff <(grep -E '^#define X264_(GPL|INTERLACED|BIT_DEPTH|CHROMA_FORMAT) ' x264_config.h) \
         <(grep -E '^#define X264_(GPL|INTERLACED|BIT_DEPTH|CHROMA_FORMAT) ' /usr/include/x264_config.h)
    cp /usr/include/x264_config.h x264_config.h
    if [[ -n $more ]]; then printf '\nCFLAGS+=%s\n' "$more" >> config.mak; fi
    make -j6 libx264.so.165
    mkdir run
    cp libx264.so.165 run/
    /lib/ld-linux-aarch64.so.1 --library-path "$PWD/run" --list /usr/bin/ffmpeg |grep -F "libx264.so.165 => $PWD/run/libx264.so.165"
    readelf -lW libx264.so.165 |grep 'GNU_STACK.*RW '
    sha256sum run/libx264.so.165 > native.sha256
} >build.log 2>&1
printf '{"built":"%s"}\n' "$target"
