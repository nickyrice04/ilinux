#!/bin/bash
# SPDX-License-Identifier: MIT
# Read-only Recovery observation. No enrollment, policy or startup-disk writer.
(
set -eu
set +x
export LC_ALL=C

LAB='/Volumes/iLinux Boot Lab'
DATA='/Volumes/iLinux Boot Lab - Data'
ORIGINAL='/Volumes/Macintosh HD'
KIT="$DATA/iLinux-RAM1"
IMAGE="$KIT/ram1.macho"
EXPECTED_SHA='5a8f3d059a89392c7baad2d56bc53be4b017468df4370a7406daa5148337b578'
UUID='^[0-9A-Fa-f]{8}(-[0-9A-Fa-f]{4}){3}-[0-9A-Fa-f]{12}$'

stop() {
    printf 'RAM1 observation stopped at %s.\n' "$1" >&2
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
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        case "$line" in
            "Security Mode:"*)
                modes=$((modes + 1))
                value="${line#Security Mode:}"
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
                esac ;;
        esac
    done <<< "$1"
    [ "$modes" = 1 ] || return 1
    printf '%s\n' "$mode"
}

policy_matches() {
    local line mode="$2" coih=0 paired=0 current='' older='' current_n=0 older_n=0
    [ "$(policy_mode "$1")" = "$mode" ] || return 1
    [ "$mode" = Reduced ] || return 0
    while IFS= read -r line || [ -n "$line" ]; do
        line="${line%$'\r'}"
        case "$line" in
            "Current OS environment: "*)
                current_n=$((current_n + 1)); current="${line#*: }" ;;
            "OS Type: "*) older_n=$((older_n + 1)); older="${line#*: }" ;;
            *": Paired") paired=$((paired + 1)) ;;
            *": Unpaired"|*": Not Paired") return 1 ;;
            *"(coih):"*)
                coih=$((coih + 1))
                [[ "$line" == *"(coih): absent" ]] || return 1 ;;
        esac
    done <<< "$1"
    [ "$paired" = 1 ] && [ "$coih" = 1 ] && [ "$current_n" -le 1 ] && [ "$older_n" -le 1 ] &&
        { [ "$current" = 'one true recoveryOS' ] ||
          { [ "$current_n" = 0 ] && [ "$older" = 'one true recoveryOS' ]; }; }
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

# Name every legacy Lab predicate separately. Keep its raw-line matching so
# these observations can be compared with the frozen v2 behavior above.
legacy_checks() {
    local line current='' older='' nc=0 no=0 paired=0 negative=0 refs=0 bad_refs=0
    local env_ok=NO pair_ok=NO ref_ok=NO
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%$'\r'}
        case "$line" in
            "Current OS environment: "*) nc=$((nc+1)); current=${line#*: } ;;
            "OS Type: "*) no=$((no+1)); older=${line#*: } ;;
            *": Paired") paired=$((paired+1)) ;;
            *": Unpaired"|*": Not Paired") negative=$((negative+1)) ;;
            *"(coih):"*) refs=$((refs+1)); [[ "$line" == *"(coih): absent" ]] || bad_refs=$((bad_refs+1)) ;;
        esac
    done <<< "$1"
    if [ "$nc" -le 1 ] && [ "$no" -le 1 ] &&
        { [ "$current" = 'one true recoveryOS' ] ||
          { [ "$nc" = 0 ] && [ "$older" = 'one true recoveryOS' ]; }; }; then env_ok=YES; fi
    if [ "$paired" = 1 ] && [ "$negative" = 0 ]; then pair_ok=YES; fi
    if [ "$refs" = 1 ] && [ "$bad_refs" = 0 ]; then ref_ok=YES; fi
    printf ' v2_environment_ok=%s v2_pair_ok=%s v2_reference_ok=%s' "$env_ok" "$pair_ok" "$ref_ok"
}

# Only counts and labels from the fixed vocabulary reach stdout. Policy text
# is passed to shell builtins in memory. Do not enable shell tracing.
policy_summary() {
    local role="$1" raw="$2" mode reported_previous line key value state
    local os=UNSEEN current=UNSEEN pair=UNSEEN integrity=UNSEEN ref=UNSEEN
    local n_os=0 n_current=0 n_pair=0 n_integrity=0 n_ref=0 v2_env_rows=0
    mode=$(policy_mode "$raw") || mode=UNKNOWN
    if policy_matches "$raw" Reduced; then reported_previous=PASS; else reported_previous=REFUSED; fi
    while IFS= read -r line || [ -n "$line" ]; do
        line=${line%$'\r'}
        case "$line" in
            "OS Type: "*|"Current OS environment: "*) v2_env_rows=$((v2_env_rows+1)) ;;
        esac
        [[ "$line" == *:* ]] || continue
        key=${line%%:*}
        key=${key#"${key%%[![:blank:]]*}"}
        key=${key%"${key##*[![:blank:]]}"}
        value=${line#*:}
        value=${value#"${value%%[![:blank:]]*}"}
        value=${value%"${value##*[![:blank:]]}"}
        case "$key" in
            "OS Type"|"Current OS environment")
                case "$value" in
                    "one true recoveryOS") state=ONE_TRUE_RECOVERY ;;
                    "1TR") state=TOKEN_1TR ;;
                    "recoveryOS") state=RECOVERY_OS ;;
                    "ordinary recoveryOS") state=ORDINARY_RECOVERY ;;
                    "macOS") state=MACOS ;;
                    *' (overriden)'|*' (overridden)') state=OVERRIDE ;;
                    *) state=OTHER ;;
                esac
                if [ "$key" = "OS Type" ]; then
                    os=$state; n_os=$((n_os+1))
                else
                    current=$state; n_current=$((n_current+1))
                fi ;;
            "OS Pairing Status"|"Recovery pairing"|"Pairing")
                n_pair=$((n_pair+1))
                case "$value" in Paired) pair=PAIRED ;; Unpaired|"Not Paired") pair=UNPAIRED ;; *) pair=OTHER ;; esac ;;
            "Pairing Integrity")
                n_integrity=$((n_integrity+1))
                case "$value" in Valid) integrity=VALID ;; Invalid) integrity=INVALID ;; *) integrity=OTHER ;; esac ;;
            *"(coih)")
                n_ref=$((n_ref+1))
                if [ "$value" = absent ]; then ref=ABSENT
                elif [[ "$value" =~ ^[[:xdigit:]]{96}$ ]]; then ref=PRESENT
                else ref=OTHER
                fi ;;
        esac
    done <<< "$raw"
    [ "$n_os" -le 1 ] || os=MULTIPLE
    [ "$n_current" -le 1 ] || current=MULTIPLE
    [ "$n_pair" -le 1 ] || pair=MULTIPLE
    [ "$n_integrity" -le 1 ] || integrity=MULTIPLE
    [ "$n_ref" -le 1 ] || ref=MULTIPLE
    printf '%s mode=%s os=%s current=%s pairing=%s integrity=%s coih=%s legacy_env_rows=%d' \
        "$role" "$mode" "$os" "$current" "$pair" "$integrity" "$ref" "$v2_env_rows"
    if [ "$role" = LAB ]; then
        printf ' v2_guard=%s' "$reported_previous"
        legacy_checks "$raw"
    fi
    printf '\n'
}

main() {
    local lab_info data_info orig_info lab_group data_group orig_group ct
    local inventory container_count volume_count container_index=-1 i lab_policy orig_policy identity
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
    lab_policy=$(/usr/bin/bputil -d -v "$lab_group" 2>/dev/null) &&
        orig_policy=$(/usr/bin/bputil -d -v "$orig_group" 2>/dev/null) || stop 'read-only policy'
    policy_summary ORIGINAL "$orig_policy"
    policy_summary LAB "$lab_policy"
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
    printf 'RAM1 observation complete. staged_image=EXACT writer_run=NO\n'
}

if [ "$#" -ne 1 ] || [ "$1" != --observe ]; then
    stop 'expected --observe'
fi
main
)
