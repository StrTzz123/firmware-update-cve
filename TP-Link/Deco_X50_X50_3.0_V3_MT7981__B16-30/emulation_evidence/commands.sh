#!/usr/bin/env bash
# On client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-30/out/commands.sh'
# Replay into a fresh subdirectory. All filenames below refer to the server.
set -euo pipefail
mode=${1:---all}
case "$mode" in
  --all|--bridge-only) ;;
  *) echo "Usage: bash commands.sh [--all|--bridge-only]" >&2; exit 2 ;;
esac
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-30"
export B=$PWD W=$PWD/_work
C=$B/out
O=$C/replay-$(date +%Y%m%d-%H%M%S)-$$
export O
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache PYTHONDONTWRITEBYTECODE=1
unset CDPATH
echo "Run directory $O"
echo 'd1d5261fe827d51ed0a6e67f9cbc2c41144bfe330fe286cb0a67f43903461ad8  sample.fw' | sha256sum -c -
mkdir "$O"
mkdir "$W"  # refuses to take over an existing scratch area
cleanup_run() {
  cd "$B"
  { date -Is; sha256sum sample.fw; pgrep -a qemu-system | awk -v b="$B/" 'index($0,b){print;next}{print $1,$2,"(other project)"}' || :; } >"$O/cleanup.txt"
  if pgrep -a qemu-system | grep -F "$B/" >/dev/null; then
    echo 'QEMU still present, keeping its files.' >>"$O/cleanup.txt"
    return 1
  fi
  rm -rf -- "$B/_work"
  echo '_work removed' >>"$O/cleanup.txt"
}
trap cleanup_run EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME"
cp "$C"/{inspect.sh,kernel.sh,prepare.py,mkinit.py,pack.sh,init,observe,init-net,observe-net,init-lan,observe-lan,run-lan.py,init-bridge,observe-bridge,run-bridge.py,run-first.py,run.py,netmods.sh,bridge.sh,check-ubi.py,collect.py} "$O/"
{ date -Is; uname -srmo; sha256sum sample.fw; file sample.fw; xxd -l 160 sample.fw; qemu-system-aarch64 --version; } >"$O/baseline.txt"
cat emu_boot_probe.py >/dev/null
binwalk sample.fw >"$O/binwalk.txt" 2>&1
7z x -o_work/zip sample.fw >"$O/extract.log" 2>&1
fw=("$W"/zip/*/*.bin)
binwalk "${fw[0]}" >"$O/inner.txt" 2>&1
dd if="${fw[0]}" of="$W/ubi.img" bs=6164 skip=1 status=none
ubireader_display_info "$W/ubi.img" >"$O/ubi.txt" 2>&1
dd if="$W/ubi.img" of="$W/ubi.aligned" bs=131072 count=209 status=none
ubireader_display_info "$W/ubi.aligned" >"$O/ubi-aligned.txt" 2>&1
ubireader_extract_images -o "$W/images" "$W/ubi.aligned" >>"$O/extract.log" 2>&1
sq=("$W"/images/ubi.aligned/*rootfs.ubifs)
unsquashfs -s "${sq[0]}" >"$O/superblock.txt" 2>&1 || :
rc=0
unsquashfs -p 4 -d "$W/rootfs" "${sq[0]}" >>"$O/extract.log" 2>&1 || rc=$?
echo "$rc" >"$O/extract.exit"
if ((rc!=0)); then
  [[ $rc == 2 ]] && grep -q 'could not create character device .*dev/console' "$O/extract.log" && grep -q 'created 2410 files' "$O/extract.log" || exit "$rc"
fi
bash "$O/inspect.sh"
python "$O/check-ubi.py" >"$O/ubi-check.txt" 2>&1
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B16-30/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || rc=$?
echo "$rc" > "$O/boot.exit"
if [[ ! -s "$O/boot.json" ]] && python -m json.tool "$O/boot.log" >/dev/null; then cp "$O/boot.log" "$O/boot.json"; fi
# Original: --json ~/lab_runs/B16-30/out/boot.json > ~/lab_runs/B16-30/out/boot.log 2>&1
cat "$O/boot.log"
cd "$W"
bash "$O/kernel.sh" >"$O/kernel-fetch.log" 2>&1
sha256sum -c <<'SUM'
9e24e2ae4db247fe7f05034b7b2d351a0c8b1e5cb0f174e58789476493fd0b97  vmlinuz-virt
a42207383e03b28cc32e7856932885c66276c3d4caf633637a03ca1086f16344  initramfs-virt
SUM
mkdir alpine
(cd alpine; gzip -dc ../initramfs-virt | cpio -idm --no-absolute-filenames 'bin/busybox' 'lib/ld-musl-aarch64.so.1' 'lib/modules/*/virtio_net.ko' 'lib/modules/*/net_failover.ko' 'lib/modules/*/failover.ko' 'lib/modules/*/virtio-rng.ko' 'lib/modules/*/virtio_mmio.ko' 'lib/modules/*/modules.dep' 'lib/modules/*/rng-core.ko')
python "$O/prepare.py" >"$O/kernels.txt" 2>&1
sha256sum Image-* >>"$O/kernels.txt"
if [[ $mode == --all ]]; then
  bash "$O/pack.sh"
  python "$O/run-first.py" vendor 14
  python "$O/run-first.py" native 100
fi
bash "$O/netmods.sh" >"$O/netmods.log" 2>&1
echo 'c04ebc74a296fc6b01472c1b0687fcf950b2d01963276a98709a671b62d16a27  modloop-virt' | sha256sum -c -
bash "$O/bridge.sh" >>"$O/netmods.log" 2>&1
if [[ $mode == --all ]]; then
  bash "$O/pack.sh" -net
  python "$O/run.py" full 172
  bash "$O/pack.sh" -lan
  python "$O/run-lan.py" lan 166
fi
bash "$O/pack.sh" -bridge
python "$O/run-bridge.py" bridge 172
cd "$B"
python "$O/collect.py"
