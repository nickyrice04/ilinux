#!/bin/bash
set -eu
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export XDG_RUNTIME_DIR=$tmp
for name in hyprctl omarchy-system-lock omarchy-hw-external-monitors omarchy-hyprland-monitor-clamshell omarchy-hw-laptop-closed omarchy-shell; do
  cat > "$tmp/$name" <<'STUB'
#!/bin/bash
echo "${0##*/} $*" >&2
case "${0##*/}" in
  omarchy-hw-external-monitors) exit "$EXTERNAL" ;;
  omarchy-hw-laptop-closed) exit "$LID" ;;
  omarchy-shell)
    [[ "$*" == "lock status" && $METHOD != timeout ]] || exit 1
    echo poll >>"$XDG_RUNTIME_DIR/polls"
    if [[ $(wc -l <"$XDG_RUNTIME_DIR/polls") -ge 2 && $METHOD == secure ]]; then
      echo '{"secure":true}'
    else
      echo '{"secure":false}'
    fi ;;
esac
STUB
  chmod +x "$tmp/$name"
done
run_case() {
  : >"$tmp/polls"
  trace=$(PATH="$tmp:$PATH" EXTERNAL="$1" LID="$2" METHOD="$3" "${HELPER:-./eyelinux-lid}" "$4" 2>&1)
  [[ ${trace##*$'\n'} == 'omarchy-hyprland-monitor-clamshell ' ]]
}
for external in 0 1; do
  run_case "$external" 0 secure close
  [[ $trace == *'hyprctl dispatch hl.dsp.dpms({ action = "disable", monitor = "eDP-1" })'* ]]
  if [[ $external == 1 ]]; then
    [[ $trace == *omarchy-system-lock*omarchy-hw-laptop-closed*hyprctl* ]]
    [[ $(wc -l <"$tmp/polls") == 2 ]]
  else
    [[ $trace != *omarchy-system-lock* && ! -s "$tmp/polls" ]]
  fi
  run_case "$external" 1 secure open
  [[ $trace == *'hyprctl dispatch hl.dsp.dpms({ action = "enable", monitor = "eDP-1" })'* ]]
  [[ $trace != *omarchy-system-lock* ]]
done
run_case 1 1 secure close
[[ $trace == *omarchy-system-lock* && $trace != *'disable'* ]]
run_case 1 0 timeout close
[[ $trace == *omarchy-system-lock*'disable'* ]]
run_case 1 0 pending close
[[ $trace == *omarchy-system-lock*'disable'* && $(wc -l <"$tmp/polls") == 12 ]]
echo 'Seven simulated lid cases passed, including quick reopen and unavailable lock IPC.'
