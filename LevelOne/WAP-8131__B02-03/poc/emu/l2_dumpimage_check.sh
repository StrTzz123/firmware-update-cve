#!/usr/bin/env bash
# B02-03 (LevelOne WAP-8131) -- Level-2 emulation: the vendor "board upgrade check" usr/bin/dumpimage -c
# run UNMODIFIED under qemu-aarch64 inside a bubblewrap jail, for the device states the tool
# distinguishes. The sysfs / MTD interfaces it reads do not exist on the x86 host, so they are
# provided as stand-ins (bind-mounted files, LD_PRELOAD ioctl shim for MEMGETINFO). Nothing of the
# vendor binary is patched.
#
# usage: l2_dumpimage_check.sh <workdir> <vendor.ubin> <forged.ubin> [forged-badcrc.ubin]
#   <workdir> must contain x/rootfs (unsquashed rootfs); the jail is built in <workdir>/jail.
# Needs: qemu-aarch64, bwrap, clang+lld (one-time, for jail/shim.so), the conda iotverify env on PATH.
# Exit codes: 0 = all scenarios ran (verdicts are in the output), 3 = harness error.
set -u
W=$1; VENDOR=$2; EVIL=$3; EVILBAD=${4:-}
RF=$W/x/rootfs
J=$W/jail
HERE=$(cd "$(dirname "$0")" && pwd)
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
VF="appsbl hlos tz sbl rpm devcfg"

# ---------------------------------------------------------------- jail (idempotent)
mkdir -p "$J/tmp" "$J/nodes/qfprom" "$J/nodes/sec" "$J/dev" "$J/bin"
printf '1' > "$J/nodes/qfprom/authenticate"
for v in $VF; do printf '0' > "$J/nodes/qfprom/${v}_version"; done
: > "$J/nodes/sec/sec_auth"
: > "$J/dev/mtd9"
cp "$HERE/lab/proc_mtd" "$J/proc_mtd"
# openssl shim: system("openssl ...") inside dumpimage keeps using the VENDOR (aarch64) openssl
printf '#!/bin/sh\nexec /tmp/qemu-aarch64 -L %s %s/usr/bin/openssl "$@"\n' "$RF" "$RF" > "$J/bin/openssl"
chmod 755 "$J/bin/openssl"
[ -x "$J/shim.so" ] || clang --target=aarch64-linux-gnu -nostdlib -shared -fPIC -fuse-ld=lld -o "$J/shim.so" "$HERE/shim.c" || { echo "HARNESS ERROR: cannot build shim.so"; exit 3; }

# run <bwrap options...> -- <dumpimage arguments...>
run() { bwrap "$@"; }
QEMU=(/tmp/qemu-aarch64 -L "$RF" "$RF/usr/bin/dumpimage")

# scenario <name> <stand-ins: none|mtd|qfprom|secauth ...>
scenario() {
	local name=$1; shift
	local T=$J/tmp/$name; rm -rf "$T"; mkdir -p "$T"
	local ARGS=(--ro-bind / / --dev /dev --bind "$T" /tmp --tmpfs /proc --tmpfs /sys
		--ro-bind /usr/bin/qemu-aarch64 /tmp/qemu-aarch64 --ro-bind "$RF" "$RF" --bind "$T" "$RF/tmp/"
		--ro-bind "$J/shim.so" "$J/shim.so" --setenv LD_PRELOAD "$J/shim.so"
		--setenv PATH "$J/bin:/usr/sbin:/usr/bin:/sbin:/bin" --chdir "$T")
	local a v
	for a in "$@"; do
		case $a in
		  mtd)    ARGS+=(--ro-bind "$J/proc_mtd" /proc/mtd --bind "$J/dev/mtd9" /dev/mtd9) ;;
		  qfprom) ARGS+=(--ro-bind "$J/nodes/qfprom/authenticate" /sys/devices/system/qfprom/qfprom0/authenticate)
		          for v in $VF; do ARGS+=(--ro-bind "$J/nodes/qfprom/${v}_version" "/sys/devices/system/qfprom/qfprom0/${v}_version"); done ;;
		  secauth) ARGS+=(--bind "$J/nodes/sec/sec_auth" /sys/sec_upgrade/sec_auth) ;;
		esac
	done
	local img rc
	for img in "$VENDOR" "$EVIL" $EVILBAD; do
		# what lib/upgrade/platform.sh image_demux() does: every section -> /tmp/<name>.bin
		run "${ARGS[@]}" -- "${QEMU[@]}" -l "$img" | awk '/^ Image .* \(/ { print $2, $3 }' | tr -d '()' > "$T/sections.txt"
		local pos sec
		while read -r pos sec; do
			[ -n "$sec" ] || continue
			run "${ARGS[@]}" -- "${QEMU[@]}" -i "$img" -o "/tmp/$sec.bin" -T flat_dt -p "$pos" "$sec" > /dev/null 2>&1
		done < "$T/sections.txt"
		echo "dumpimage -c $(basename "$img" | sed 's/ (2)//')  [sha256 $(sha256sum "$img" | cut -c1-16)...]"
		run "${ARGS[@]}" -- "${QEMU[@]}" -c "$img" > "$T/out.txt" 2>&1
		rc=$?
		sed 's/^/    | /' "$T/out.txt" | cut -c1-170
		if grep -q "^bwrap:" "$T/out.txt"; then echo "    -> HARNESS ERROR (bubblewrap)"; exit 3; fi
		echo "    -> exit code $rc"
		if [ -s "$J/nodes/sec/sec_auth" ]; then
			echo "    -> lines written to /sys/sec_upgrade/sec_auth (\"<sw_id> <path>\" per section, handed to TrustZone):"
			# the tool writes "  <sw_id> <path>" records back to back (format "%s %s", no separator)
			sed 's/0x/\n0x/g' "$J/nodes/sec/sec_auth" | grep '^0x' | sed 's/^ */       /'
			: > "$J/nodes/sec/sec_auth"
		fi
		rm -f "$T"/*.bin
	done
}

echo "# Level-2 (qemu-user) run of the vendor /usr/bin/dumpimage -c, $(date -Is), $(uname -m) host, $(qemu-aarch64 --version | head -1)"
echo "# qemu-aarch64 -L <rootfs> <rootfs>/usr/bin/dumpimage -c <image>, inside: bwrap --ro-bind / / --dev /dev --bind <tmp> /tmp --tmpfs /proc --tmpfs /sys [+ stand-in nodes]"
echo
echo "## 1. unfused / un-provisioned chip: neither /sys/sec_upgrade/sec_auth nor qfprom0/authenticate exists"
scenario unfused none
echo
echo "## 2. /sys/sec_upgrade/sec_auth present (TrustZone secure-upgrade driver), with /proc/mtd 'kernel' + MEMGETINFO stand-ins"
scenario tz mtd secauth
echo
echo "## 2b. sec_auth present but no 'kernel' MTD partition reachable (tool cannot locate the kernel volume)"
scenario tz_nomtd secauth
echo
echo "## 3. QFPROM secure boot fused: qfprom0/authenticate = '1', with /proc/mtd, MEMGETINFO and QFPROM *._version stand-ins"
scenario qfprom1 mtd qfprom
