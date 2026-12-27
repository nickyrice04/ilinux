#!/bin/sh
# Apply the two patches to private copies, build both file readers and run every offline check.
# Nothing here starts a translator, a selected file, a display or an installed command.
set -eu
cd "$(dirname "$0")"
here=$PWD
summit=$(realpath ../..)
run() { taskset -c 4 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- "$@"; }
rm -rf build
mkdir -p build/new build/game build/tree/desktop/test build/tree/eyelinux
cp "$summit/desktop/game_check.py" build/tree/desktop/
cp "$summit/desktop/test/game_revision.py" build/tree/desktop/test/
cp -r "$summit/eyelinux/src" "$summit/eyelinux/tests" build/tree/eyelinux/
for p in checker app; do run patch -s --fuzz=0 -p1 -d build/tree < "candidate/$p.patch"; done
cp build/tree/desktop/game_check.py build/new/

core="-std=c++17 -O0 -fPIC $(pkg-config --cflags Qt6Core)"
full="-std=c++17 -O0 -g0 -fPIC --param ggc-min-expand=15 --param ggc-min-heapsize=98304 $(pkg-config --cflags Qt6Core Qt6Gui Qt6Qml)"
new=build/tree/eyelinux/src
run g++ $core -I"$summit/eyelinux/src" -c "$summit/eyelinux/src/gamefile.cpp" -o build/base.o
run g++ $core -Wall -Wextra -I$new -c $new/gamefile.cpp -o build/new.o
run g++ $core -I$new -c tests/kind_main.cpp -o build/main.o
for v in base new; do run g++ -o build/$v-kind build/main.o build/$v.o $(pkg-config --libs Qt6Core); done

run python3 -IB tests/extract_app_tests.py build/tree/eyelinux/tests/eyelinux_tests.cpp > build/game/app.cpp
run "$(qmake6 -query QT_HOST_LIBEXECS)/moc" $new/backend.h -o build/game/moc.cpp
run g++ $full -I$new -c build/game/app.cpp -o build/game/app.o
run g++ $full -I$new -c build/game/moc.cpp -o build/game/moc.o
run g++ $full -I$new -c $new/backend.cpp -o build/game/backend.o
run g++ $full -I$new -c tests/silent.cpp -o build/game/silent.o
libs=$(pkg-config --libs Qt6Core Qt6Gui Qt6Qml)
run g++ -o build/game/app build/game/app.o build/game/moc.o build/game/backend.o build/new.o $libs
for v in base new; do run g++ -o build/game/silent-$v build/game/silent.o build/game/moc.o build/game/backend.o build/$v.o $libs; done

echo "== routes"; run python3 -IB tests/test_routes.py
run python3 -IB tests/test_routes.py --table
clean() { env -i PATH=/usr/bin HOME="$here/build/game" TMPDIR="$here/build/game" "$@"; }
echo "== app tests with the real backend and stand-in launchers"; clean taskset -c 4 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- build/game/app
run python3 -IBc "import sys; sys.path.insert(0,'$here/tests'); import fixtures, os
p='$here/build/game/libgame.so'; open(p,'wb').write(fixtures.elf(3,soname=b'libgame.so')); os.chmod(p,0o700)"
for v in base new; do echo "== opening an i386 library, $v reader"; clean taskset -c 4 nice -n 19 prlimit --as=402653184 --cpu=45 --core=0 --fsize=8388608 -- build/game/silent-$v "$here/build/game/libgame.so" "$summit/desktop/legacy_launch.py"; done
echo "== real x86 headers already in the project"
cd "$summit/.."
run python3 -IB "$here/tests/real_headers.py" summit/desktop/lab gains/bin summit/graphics/bin/x86
