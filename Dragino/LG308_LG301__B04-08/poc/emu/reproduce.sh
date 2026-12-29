#!/usr/bin/env bash
# End-to-end reproduction of the B04-08 full-system emulation evidence.
#
# usage:   poc/emu/reproduce.sh <firmware.bin> <workdir> <outdir>
# example: poc/emu/reproduce.sh \
#            ~/FirmwareUpdateAudit/downloads/batch_04/dragino/dragino-lgw--v5.4.1773647212-squashfs-sysupgrade.bin \
#            /tmp/b04-08 /tmp/b04-08-out
#
# <workdir>   scratch (about 300 MB): extracted rootfs, Debian kernel package, guest.cpio.
#             Delete it afterwards; it is not evidence.
# <outdir>    evidence of this run: extract.log, prepare.log, qemu.txt, console.log,
#             observer.log, transcript.txt, *.stdout/*.stderr, run.json
#
# Needs: unsquashfs (conda env iotverify), dpkg-deb, tar, curl, qemu-system-mips,
#        ssh (OpenSSH >= 8.4 for SSH_ASKPASS_REQUIRE), setsid, and network access to
#        archive.debian.org for the pinned kernel package (or set B04_KERNEL_DEB to a
#        local copy of linux-image-4.19.0-21-4kc-malta_4.19.249-2_mips.deb).
#        One QEMU VM is started and stopped again.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
fw=$(realpath "$1"); work=$(realpath -m "$2"); out=$(realpath -m "$3")
[ -f "$fw" ] || { echo "firmware not found: $fw" >&2; exit 2; }
[ -e "$work" ] && { echo "workdir exists, choose a fresh one: $work" >&2; exit 2; }
[ -e "$out" ] && { echo "outdir exists, choose a fresh one: $out" >&2; exit 2; }
mkdir -p "$work" "$out"
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
PYTHONDONTWRITEBYTECODE=1

echo "== firmware"
sha256sum "$fw" | tee "$out/firmware.sha256"
echo "668bd83aa2b66dc9293f486103f11f8cd26d3a6d6b957e48c5d26bac4b298300  $fw" | sha256sum -c -

echo "== 1/3 SquashFS rootfs at offset 0x160000"
# unsquashfs exits 2 only because an unprivileged user cannot create /dev/console
# (see <outdir>/extract.log: "created 2248 files", "created 429 symlinks").
rc=0
unsquashfs -processors 2 -no-progress -offset 1441792 -dest "$work/rootfs" "$fw" > "$out/extract.log" 2>&1 || rc=$?
if [ "$rc" -ne 0 ] && ! { [ "$rc" -eq 2 ] && command grep -q 'dev/console.*superuser' "$out/extract.log"; }; then
    echo "unsquashfs failed (rc=$rc)" >&2; exit 1
fi

echo "== 2/3 guest initramfs (vendor rootfs + matching 4.19 Malta kernel modules + lab hooks)"
if [ -n "${B04_KERNEL_DEB:-}" ]; then mkdir -p "$work/emu"; cp "$B04_KERNEL_DEB" "$work/emu/kernel.deb"; fi
python3 -I "$here/prepare.py" --rootfs "$work/rootfs" --work "$work/emu" > "$out/prepare.log" 2>&1

echo "== 3/3 boot in qemu-system-mips and send the PoC requests"
python3 -I "$here/run_vm.py" --work "$work/emu" --out "$out/run" > "$out/run_vm.log" 2>&1

echo "== result"
python3 -I - "$out/run/run.json" <<'EOF'
import json, sys
d = json.load(open(sys.argv[1]))
print('http ready after %s s, QEMU ran %s s, exit code %s, left over: %s' % (
    d.get('http_ready_after_s'), d['elapsed_s'], d['qemu_exitcode'], d['qemu_left_with_tag']))
for p in d['probes']:
    print('%-40s exit=%-3s %s' % (p['label'], p['exit'], p['first_line']))
EOF
echo "transcript: $out/run/transcript.txt"
echo "remove the scratch directory now: rm -rf $work"
