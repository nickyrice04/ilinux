#!/bin/bash
# apply, check and undo in a make-believe home, with a stand-in for systemctl. Touches nothing outside ./work-install.
set -u; cd "$(dirname "$(realpath "$0")")"; W=$PWD/work-install; rm -rf "$W"; mkdir -p "$W/bin" "$W/home/.local/lib/other" "$W/home/.config/systemd/user"; echo x > "$W/home/.config/systemd/user/other.service"; trap 'rm -rf "$W"' EXIT; bad=0
cat > "$W/bin/systemctl" <<'S'
#!/bin/bash
echo "$*" >> "$HOME/calls"
case "$*" in *CPUWeight*) echo "${WEIGHT:-30}" ;; *Current*|*NSec*) echo 1000000 ;; *is-enabled*|*is-active*) [ -e "$HOME/on" ] ;; *"enable --now"*) touch "$HOME/on" ;; *"disable --now"*) rm -f "$HOME/on" ;; esac
S
chmod +x "$W/bin/systemctl"; export HOME=$W/home PATH=$W/bin:$PATH; L=$HOME/.local/lib/eyelinux-yield; U=$HOME/.config/systemd/user/eyelinux-yield.service
list() { (cd "$HOME"; find . -type f ! -name calls -exec sha256sum {} + | sort -k2; find . -type d | sort); }
ok() { if eval "$2"; then echo "ok   $1"; else echo "FAIL $1"; bad=1; fi; }
B=$(list)
ok "refuses when background work has full weight" '! WEIGHT=100 ./apply.sh >/dev/null && [ "$(list)" = "$B" ]'
mkdir -p "$L"; echo mine > "$L/yieldd"; ok "refuses to overwrite a stranger's file" '! ./apply.sh >/dev/null && [ "$(cat "$L/yieldd")" = mine ]'; rm -r "$L"
ok "installs" './apply.sh | grep -qx OK && [ -x "$L/yieldd" ] && [ -f "$U" ]'; A=$(list)
ok "again changes nothing" './apply.sh | grep -qx OK && [ "$(list)" = "$A" ]'
ok "undo gives the exact state from before" './undo.sh | grep -q "^Undone.$" && [ "$(list | grep -v "local/state$")" = "$(echo "$B" | grep -v "local/state$")" ]'
ok "undo again is harmless" './undo.sh | grep -q "nothing to undo"'
./apply.sh >/dev/null; echo mytool >> "$L/programs.txt"; ok "an edited list survives an update" './apply.sh | grep -q "kept your edited" && grep -qx mytool "$L/programs.txt"'
ok "and undo keeps it and says so" './undo.sh | grep -q "kept, it was edited" && [ -e "$L/programs.txt" ] && [ ! -e "$L/yieldd" ] && [ ! -e "$U" ]'
ok "check says not installed or incomplete" '! ./check.sh >/dev/null'
[ $bad = 0 ] && echo OK || { echo FAILED; exit 1; }
