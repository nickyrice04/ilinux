#!/bin/bash
# SPDX-License-Identifier: MIT
# Lab-only Kernel CTRR correction, then the same USB1 enrollment as before.
# Offline review revision. An authorized handoff must supply --reenroll-approved.
(
set -eu
set +x
export LC_ALL=C

LAB='/Volumes/iLinux Boot Lab'
DATA='/Volumes/iLinux Boot Lab - Data'
ORIGINAL='/Volumes/Macintosh HD'
KIT="$DATA/iLinux-USB1"
IMAGE="$KIT/usb1.macho"
EXPECTED_SHA='69f90c75f7ba2bb201d90061b235e414db2aacbecd6d474e388afa8122ff9e59'
UUID='^[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}$'

stop() {
    printf 'USB1 enrollment stopped at %s. Keep the Linux test on hold.\n' "$1" >&2
    exit 1
}

plist() {
    printf '%s' "$1" | /usr/bin/plutil -extract "$2" raw -expect "$3" -o - - 2>/dev/null
}

mount_info() {
    [ -d "$1" ] && [ ! -L "$1" ] && /usr/sbin/diskutil info -plist "$1" 2>/dev/null
}

mount_matches() {
    [ "$(plist "$1" MountPoint string)" = "$2" ] &&
    [ "$(plist "$1" VolumeName string)" = "$3" ] &&
    [ "$(plist "$1" Internal bool)" = true ]
}

role_matches() {
    local spec="$1" role="$2" target_id target_uuid row index count=0
    target_id=$(plist "$spec" DeviceIdentifier string) || return 1
    target_uuid=$(plist "$spec" VolumeUUID string) || return 1
    [[ "$target_id" =~ ^disk[0-9]+s[0-9]+$ && "$target_uuid" =~ $UUID ]] || return 1
    for ((index=0; index<volume_count; index++)); do
        row="Containers.$container_index.Volumes.$index"
        [ "$(plist "$inventory" "$row.DeviceIdentifier" string)" = "$target_id" ] || continue
        count=$((count + 1))
        [ "$(plist "$inventory" "$row.APFSVolumeUUID" string)" = "$target_uuid" ] || return 1
        [ "$(plist "$inventory" "$row.Roles" array)" = 1 ] || return 1
        [ "$(plist "$inventory" "$row.Roles.0" string)" = "$role" ] || return 1
    done
    [ "$count" = 1 ]
}

policy_mode() {
    local line value mode='' detail modes=0
    local grammar='^[[:blank:]]+(Full|Reduced|Permissive)([[:blank:]].*)?$'
    local mode_label='^[[:blank:]]*Security Mode[[:blank:]]*:'
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        if [[ "$line" =~ $mode_label ]]; then
            modes=$((modes + 1))
            value="${line#*:}"
            [[ "$value" =~ $grammar ]] || return 1
            mode="${BASH_REMATCH[1]}"
            detail="${BASH_REMATCH[2]-}"
            detail="${detail#"${detail%%[![:blank:]]*}"}"
            detail="${detail%"${detail##*[![:blank:]]}"}"
            case "$mode/$detail" in
                */|*/Security) ;;
                'Full/(smb0): absent'|'Full/(smb0): 0'|'Full/(smb0): false') ;;
                'Reduced/(smb0): 1'|'Reduced/(smb0): true') ;;
                'Permissive/(smb0, smb1): 1'|'Permissive/(smb0, smb1): true') ;;
                *) return 1 ;;
            esac
        fi
    done <<< "$1"
    [ "$modes" = 1 ] || return 1
    printf '%s\n' "$mode"
}

# Use named rows from the same policy display as the read-only observer.
# Output only a fixed reason. Keep raw policy strings in this process.
lab_recovery_guard() {
    local raw="$1" key value line
    local environments=0 pairs=0 references=0 integrities=0
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%$'\r'}
        [[ "$line" == *:* ]] || continue
        key=${line%%:*}
        key=${key#"${key%%[![:blank:]]*}"}
        key=${key%"${key##*[![:blank:]]}"}
        value=${line#*:}
        value=${value#"${value%%[![:blank:]]*}"}
        value=${value%"${value##*[![:blank:]]}"}
        case "$key" in
            "OS Type"|"Current OS environment")
                environments=$((environments + 1))
                [ "$value" = 'one true recoveryOS' ] || stop 'Lab Recovery environment value' ;;
            "OS Pairing Status"|"Recovery pairing"|"Pairing")
                pairs=$((pairs + 1))
                [ "$value" = Paired ] || stop 'Lab pairing value' ;;
            "Pairing Integrity")
                integrities=$((integrities + 1))
                [ "$value" = Valid ] || stop 'Lab pairing integrity' ;;
            *"(coih)")
                references=$((references + 1))
                [ "$value" = absent ] || stop 'Lab prior custom reference' ;;
            *)
                case "$value" in
                    Paired|Unpaired|"Not Paired") stop 'unexpected pairing label' ;;
                esac ;;
        esac
    done <<< "$raw"
    [ "$environments" = 1 ] || stop 'Lab Recovery environment row count'
    [ "$pairs" = 1 ] || stop 'Lab pairing row count'
    [ "$references" = 1 ] || stop 'Lab custom reference row count'
    [ "$integrities" -le 1 ] || stop 'Lab pairing integrity row count'
}

digest_image() {
    local reply
    if [ -x /sbin/sha256 ]; then
        /sbin/sha256 -q "$1"
    elif [ -x /usr/bin/shasum ]; then
        reply=$(/usr/bin/shasum -a 256 "$1") || return 1
        printf '%s\n' "${reply%% *}"
    elif [ -x /usr/bin/openssl ]; then
        reply=$(/usr/bin/openssl dgst -sha256 "$1") || return 1
        printf '%s\n' "${reply##* }"
    else
        return 1
    fi
}

# The installed 26B131 formatter prints the Permissive row with a conjunction.
# The enrollment parser above predates a Permissive Lab in Recovery.
lab_mode_state() {
    local line value mode='' detail modes=0
    local grammar='^[[:blank:]]+(Full|Reduced|Permissive)([[:blank:]].*)?$'
    local mode_label='^[[:blank:]]*Security Mode[[:blank:]]*:'
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        if [[ "$line" =~ $mode_label ]]; then
            modes=$((modes + 1))
            value="${line#*:}"
            [[ "$value" =~ $grammar ]] || return 1
            mode="${BASH_REMATCH[1]}"
            detail="${BASH_REMATCH[2]-}"
            detail="${detail#"${detail%%[![:blank:]]*}"}"
            detail="${detail%"${detail##*[![:blank:]]}"}"
            case "$mode/$detail" in
                */|*/Security) ;;
                'Full/(smb0): absent'|'Full/(smb0): 0'|'Full/(smb0): false') ;;
                'Reduced/(smb0): 1'|'Reduced/(smb0): true') ;;
                'Permissive/(smb0, smb1): 1'|'Permissive/(smb0, smb1): true') ;;
                'Permissive/(smb0 && smb1): 1'|'Permissive/(smb0 && smb1): true') ;;
                *) return 1 ;;
            esac
        fi
    done <<< "$1"
    [ "$modes" = 1 ] || return 1
    printf '%s\n' "$mode"
}

# Exactly one recognized Kernel CTRR row. Prints Enabled or Disabled.
ctrr_state() {
    local line value state='' detail rows=0
    local grammar='^[[:blank:]]+(Enabled|Disabled)([[:blank:]].*)?$'
    local label='^[[:blank:]]*Kernel CTRR Status[[:blank:]]*:'
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        if [[ "$line" =~ $label ]]; then
            rows=$((rows + 1))
            value="${line#*:}"
            [[ "$value" =~ $grammar ]] || return 1
            state="${BASH_REMATCH[1]}"
            detail="${BASH_REMATCH[2]-}"
            detail="${detail#"${detail%%[![:blank:]]*}"}"
            detail="${detail%"${detail##*[![:blank:]]}"}"
            case "$state/$detail" in
                Enabled/|'Enabled/(sip2): absent') ;;
                Disabled/|'Disabled/(sip2): 1'|'Disabled/(sip2): true') ;;
                *) return 1 ;;
            esac
        fi
    done <<< "$1"
    [ "$rows" = 1 ] || return 1
    printf '%s\n' "$state"
}

# The enrollment guard's named rows, for a Lab that may already select USB1.
# The custom reference row must exist once. Its value is neither compared nor printed.
lab_pairing_guard() {
    local raw="$1" key value line
    local environments=0 pairs=0 references=0 integrities=0
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%$'\r'}
        [[ "$line" == *:* ]] || continue
        key=${line%%:*}
        key=${key#"${key%%[![:blank:]]*}"}
        key=${key%"${key##*[![:blank:]]}"}
        value=${line#*:}
        value=${value#"${value%%[![:blank:]]*}"}
        value=${value%"${value##*[![:blank:]]}"}
        case "$key" in
            "OS Type"|"Current OS environment")
                environments=$((environments + 1))
                [ "$value" = 'one true recoveryOS' ] || stop 'Lab Recovery environment value' ;;
            "OS Pairing Status"|"Recovery pairing"|"Pairing")
                pairs=$((pairs + 1))
                [ "$value" = Paired ] || stop 'Lab pairing value' ;;
            "Pairing Integrity")
                integrities=$((integrities + 1))
                [ "$value" = Valid ] || stop 'Lab pairing integrity' ;;
            *"(coih)")
                references=$((references + 1))
                [[ "$value" =~ ^[0-9A-Za-z]{1,128}$ ]] || stop 'Lab custom reference value' ;;
            *)
                case "$value" in
                    Paired|Unpaired|"Not Paired") stop 'unexpected pairing label' ;;
                esac ;;
        esac
    done <<< "$raw"
    [ "$environments" = 1 ] || stop 'Lab Recovery environment row count'
    [ "$pairs" = 1 ] || stop 'Lab pairing row count'
    [ "$references" = 1 ] || stop 'Lab custom reference row count'
    [ "$integrities" -le 1 ] || stop 'Lab pairing integrity row count'
}

# Read both policies. Macintosh HD must stay Full and the Lab must be the
# paired Permissive target. Sets the caller's lab_policy and ctrr.
policies_checked() {
    lab_policy=$(/usr/bin/bputil -d -v "$lab_group" 2>/dev/null) &&
        orig_policy=$(/usr/bin/bputil -d -v "$orig_group" 2>/dev/null) || stop 'read-only policy'
    orig_mode=$(policy_mode "$orig_policy") || stop 'Macintosh HD policy format'
    [ "$orig_mode" = Full ] || stop 'Macintosh HD Full Security mismatch'
    lab_mode=$(lab_mode_state "$lab_policy") || stop 'Lab policy format'
    [ "$lab_mode" = Permissive ] || stop 'Lab Permissive Security mismatch'
    lab_pairing_guard "$lab_policy"
    ctrr=$(ctrr_state "$lab_policy") || ctrr=Unknown
}

main() {
    local lab_info data_info orig_info lab_group data_group orig_group ct
    local inventory container_count volume_count container_index=-1 i lab_policy orig_policy orig_mode lab_mode identity
    local ctrr final=Unknown
    [ "$(/usr/bin/id -u)" = 0 ] &&
        [ "$(/usr/sbin/sysctl -n hw.model 2>/dev/null)" = Mac17,6 ] || stop 'Recovery model'
    [ -d /System/Installation/CDIS ] || stop 'Recovery environment'
    lab_info=$(mount_info "$LAB") && data_info=$(mount_info "$DATA") &&
        orig_info=$(mount_info "$ORIGINAL") || stop 'named volume mount'
    mount_matches "$lab_info" "$LAB" 'iLinux Boot Lab' &&
        mount_matches "$data_info" "$DATA" 'iLinux Boot Lab - Data' &&
        mount_matches "$orig_info" "$ORIGINAL" 'Macintosh HD' || stop 'internal volume identity'
    [ "$(/usr/bin/plutil -extract ProductBuildVersion raw -o - \
        "$LAB/System/Library/CoreServices/SystemVersion.plist" 2>/dev/null)" = 26B131 ] ||
        stop 'Lab build'
    lab_group=$(plist "$lab_info" APFSVolumeGroupID string) &&
        data_group=$(plist "$data_info" APFSVolumeGroupID string) &&
        orig_group=$(plist "$orig_info" APFSVolumeGroupID string) || stop 'volume groups'
    [[ "$lab_group" =~ $UUID && "$data_group" = "$lab_group" &&
       "$orig_group" =~ $UUID && "$orig_group" != "$lab_group" ]] || stop 'group separation'
    ct=$(plist "$lab_info" APFSContainerReference string) || stop 'Lab container'
    [[ "$ct" =~ ^disk[0-9]+$ && "$ct" = "$(plist "$data_info" APFSContainerReference string)" &&
       "$ct" = "$(plist "$orig_info" APFSContainerReference string)" ]] || stop 'container binding'
    inventory=$(/usr/sbin/diskutil apfs list -plist 2>/dev/null) || stop 'APFS inventory'
    container_count=$(plist "$inventory" Containers array) || stop 'APFS inventory shape'
    [[ "$container_count" =~ ^[0-9]{1,3}$ ]] && [ "$container_count" -le 128 ] || stop 'APFS inventory shape'
    for ((i=0; i<container_count; i++)); do
        [ "$(plist "$inventory" "Containers.$i.ContainerReference" string)" = "$ct" ] || continue
        [ "$container_index" = -1 ] || stop 'duplicate container'
        container_index=$i
    done
    [ "$container_index" != -1 ] || stop 'Lab container missing'
    volume_count=$(plist "$inventory" "Containers.$container_index.Volumes" array) || stop 'volume inventory shape'
    [[ "$volume_count" =~ ^[0-9]{1,3}$ ]] && [ "$volume_count" -le 256 ] || stop 'volume inventory shape'
    role_matches "$lab_info" System && role_matches "$data_info" Data &&
        role_matches "$orig_info" System || stop 'System and Data roles'
    policies_checked
    [ "$ctrr" != Unknown ] || stop 'Lab Kernel CTRR format'
    [ -d "$KIT" ] && [ ! -L "$KIT" ] && [ -f "$IMAGE" ] && [ ! -L "$IMAGE" ] ||
        stop 'staged fileset path'
    [ "$(/usr/bin/stat -f '%u:%Lp' "$KIT")" = '0:700' ] &&
        [ "$(/usr/bin/stat -f '%u:%Lp' "$IMAGE")" = '0:600' ] || stop 'staged file ownership'
    [ "$(/usr/bin/stat -f %z "$IMAGE")" = 153190400 ] || stop 'staged file length'
    identity=$(/usr/bin/stat -f '%d:%i:%z:%m:%c' "$IMAGE") || stop 'staged file metadata'
    [ "$(digest_image "$IMAGE" 2>/dev/null)" = "$EXPECTED_SHA" ] &&
        [ "$(/usr/bin/stat -f '%d:%i:%z:%m:%c' "$IMAGE")" = "$identity" ] ||
        stop 'staged file SHA-256'
    [ "$(plist "$(mount_info "$LAB")" APFSVolumeGroupID string)" = "$lab_group" ] &&
        [ "$(plist "$(mount_info "$DATA")" APFSVolumeGroupID string)" = "$data_group" ] ||
        stop 'last target check'
    if [ "$ctrr" = Enabled ]; then
        printf 'USB1 exact file verified. Lab Kernel CTRR is Enabled. Keep recording off while Apple authenticates the policy change.\n'
        /usr/bin/bputil -nc -v "$lab_group" </dev/tty || stop 'Apple policy outcome unconfirmed'
        policies_checked
        [ "$ctrr" = Disabled ] ||
            printf 'USB1 policy step returned, but Lab Kernel CTRR reads %s. Enrolling the same object keeps the Lab usable.\n' "$ctrr" >&2
        [ "$(plist "$(mount_info "$LAB")" APFSVolumeGroupID string)" = "$lab_group" ] &&
            [ "$(plist "$(mount_info "$DATA")" APFSVolumeGroupID string)" = "$data_group" ] &&
            [ "$(/usr/bin/stat -f '%d:%i:%z:%m:%c' "$IMAGE")" = "$identity" ] ||
            stop 'target check after policy'
    else
        printf 'USB1 exact file verified. Lab Kernel CTRR is already Disabled. Keep recording off while Apple authenticates.\n'
    fi
    if /usr/bin/kmutil configure-boot --custom-boot-object "$IMAGE" --volume "$LAB" --compress </dev/tty; then
        if lab_policy=$(/usr/bin/bputil -d -v "$lab_group" 2>/dev/null); then
            final=$(ctrr_state "$lab_policy") || final=Unknown
        fi
        if [ "$final" = Disabled ]; then
            printf 'USB1 Apple writer finished with Lab Kernel CTRR Disabled. Return to Macintosh HD for exact readback before any USB1 boot.\n'
        else
            printf 'USB1 Apple writer finished, but Lab Kernel CTRR reads %s. Return to Macintosh HD, keep the Linux test on hold and report this line.\n' "$final" >&2
            exit 4
        fi
    else
        stop 'Apple writer outcome unconfirmed'
    fi
}

if [ "$#" -ne 1 ] || [ "$1" != --reenroll-approved ]; then
    stop 'missing approved re-enrollment invocation'
fi

main
)
