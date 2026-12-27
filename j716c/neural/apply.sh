#!/bin/bash
# Installs the command "neural" and its Python library for this user. No root, nothing at start-up, no service.
# Adds about 180 MB in ~/.local/share/neural-engine and one link in ~/.local/bin. Undo with undo.sh.
. "$(dirname "$(realpath "$0")")/install/lib.sh"
case $(state) in
  current) echo "Already installed. Nothing to do."; exec "$here/check.sh" ;;
  foreign) die "$data or $command exists and is not from this package. Nothing was changed." ;;
esac
[ "$(uname -m)" = aarch64 ] && [ "$(python3 -c 'import sys; print(*sys.version_info[:2])')" = "3 14" ] || die "This needs the ARM build of Python 3.14."
command -v bwrap systemd-run taskset > /dev/null || die "bubblewrap, systemd-run or taskset is missing."
[ "$(sha256sum "$here/bin/vane" | cut -c1-8)" = $vane ] || die "The compiler is not the reviewed one."
new=$data.new; rm -rf "$new"; mkdir -p "$new/bin" "$(dirname "$command")"
trap 'rm -rf "$new"' EXIT
python3 -m venv --without-pip "$new/venv"
"$here/env/venv/bin/python" -m pip --python "$new/venv/bin/python" install -q --no-index --no-deps --require-hashes --no-compile \
  --disable-pip-version-check --find-links "$here/install/wheels" -r "$here/install/requirements.txt"
cp -r "$here/tool/neural_engine" "$new/"; rm -rf "$new/neural_engine/__pycache__"
cp "$here/bin/vane" "$new/bin/"; cp -r "$here/install/licenses" "$new/"; install -m 755 "$here/install/neural" "$new/neural"
"$new/venv/bin/python" -I -m compileall -q "$new/neural_engine" "$new/venv/lib" || true
content > "$new/content"
rm -rf "$data.old"; [ ! -e "$data" ] || mv "$data" "$data.old"; mv "$new" "$data"; rm -rf "$data.old"
ln -sfn "$data/neural" "$command"
echo "Installed: $(du -sm "$data" | cut -f1) MB in $data"
exec "$here/check.sh"
