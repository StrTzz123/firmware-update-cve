#!/bin/sh
# Build the guest initramfs and boot the DIR-1260 PoC VM inside a loopback-only network namespace.
#
# usage: run_vm.sh <workdir> <firmware.bin> <forged_firmware.bin> [control_firmware.bin]
#   <workdir>/rootfs       : vendor SquashFS tree (unsquashfs -o 3407872 <firmware.bin>)
#   <workdir>/linux        : extracted linux-image-4.19.0-21-4kc-malta (Debian buster, mipsel)
#   <workdir>/tools        : extracted busybox-static (Debian bookworm, mipsel)
# Everything the run produces goes to <workdir>/run/ ; create <workdir>/run/STOP to end the VM.
set -eu
set -o pipefail
W=$1
FW=$2
EVIL=$3
CTL=${4:-}
HERE=$(cd "$(dirname "$0")" && pwd)
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
KERNEL=$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta
MODS=$W/linux/lib/modules/4.19.0-21-4kc-malta/kernel
RUN=$W/run
rm -rf "$RUN"
mkdir -p "$RUN"

unsquashfs -lln -o 3407872 "$FW" > "$RUN/squashfs-listing.txt" 2>&1 || true
EXTRA="--extra fw/evil.bin=$EVIL"
[ -n "$CTL" ] && EXTRA="$EXTRA --extra fw/control.bin=$CTL"
python3 "$HERE/build_initrd.py" --rootfs "$W/rootfs" --nodes "$RUN/squashfs-listing.txt" \
    --modules "$MODS" --busybox "$W/tools/bin/busybox" \
    --mii "$HOME/datasets/kernels/malta_419_modules/mii.ko" --pcnet32 "$HOME/datasets/kernels/malta_419_modules/pcnet32.ko" \
    --lab "$HERE/lab" --out "$W/boot.cpio.gz" $EXTRA | tee "$RUN/pack.log"

cat > "$RUN/fake_config.json" <<EOF
{
  "firmware": "$EVIL",
  "profile": "DIR_1260_MT7621D_NON4RU",
  "dir": "pub/router/DIR-1260",
  "name": "DIR_1260_MT7621D_NON4RU_9.9.9_release",
  "version": "9.9.9",
  "dislocation_body": "DIR_1260_MT7621D_NON4RU\tpub/router/DIR-1260\n",
  "exclude_body": "\n",
  "latest_body": "link\tpub/router/DIR-1260/DIR_1260_MT7621D_NON4RU_9.9.9_release\n"
}
EOF
mkdir -p "$RUN/cmds"; cp "$W"/queue/*.cmd "$RUN/cmds/" 2>/dev/null; cp "$HERE/vmd.py" "$HERE/fake_server.py" "$RUN/"
sha256sum "$FW" "$EVIL" ${CTL:+"$CTL"} > "$RUN/inputs.sha256"

# loopback-only namespace: the guest (slirp, restrict=off) can reach nothing but the fake server.
# 192.0.2.1 is the address the router's resolver returns for every name when it has no upstream
# (dnsmasq --address=/#/192.0.2.1), so the fake server also listens there = "the attacker's IP".
exec unshare -Urn sh -c 'ip link set lo up; ip addr add 192.0.2.1/32 dev lo; exec python3 "$1" --out "$2" --kernel "$3" --initrd "$4" --fake-config "$5"' \
    sh "$HERE/vmd.py" "$RUN" "$KERNEL" "$W/boot.cpio.gz" "$RUN/fake_config.json"
