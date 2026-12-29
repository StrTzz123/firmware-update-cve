#!/usr/bin/env bash
# On the server: bash ~/lab_runs/B15-10/out/commands.sh [--all]
# A fresh output directory protects the original records. --all replays early
# diagnostic attempts as well. Only one VM runs at a time, within this project.
set -eo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B15-10
set -eu
export PYTHONDONTWRITEBYTECODE=1
umask 077
base=$PWD
work=$base/_work
out=$base/out
export TMPDIR="$work/tmp" XDG_CACHE_HOME="$work/cache" XDG_CONFIG_HOME="$work/config" XDG_DATA_HOME="$work/data"
export HISTFILE=/dev/null

src="$out"
case "${1:-}" in
  "") stages="lan" ;;
  --all) stages="native extended assisted network lan" ;;
  *) echo 'Usage: bash out/commands.sh [--all]' >&2; exit 2 ;;
esac
echo 'a7455b914543860feb722b982a7afc510d3857575acace4774b7801cd037e3a3  sample.fw' | sha256sum -c -
out=$(mktemp -d "$src/replay-$(date +%Y%m%d-%H%M%S)-XXXXXX")
echo "Results go to $out"
mkdir "$work"  # fail if a working directory already exists
cleanup() {
{
  date -Is
  echo "pgrep -a qemu-system (unrelated argv omitted)"
  (pgrep -a qemu-system || :) | awk -v root="$base/" 'index($0, root) || / -name B15-10-/ {print; next} {print $1,$2,"[unrelated]"}'
  if (pgrep -a qemu-system || :) | grep -F "$base/" >/dev/null; then
    echo 'VM still using this directory. Keeping _work.'; return 1
  fi
  echo 'No VM for this run.'
  if [ "$work" = "$HOME/lab_runs/B15-10/_work" ] && [ ! -L "$work" ]; then
    rm -rf -- "$work"
  fi
  test ! -e "$work" && echo '_work removed'
  echo 'a7455b914543860feb722b982a7afc510d3857575acace4774b7801cd037e3a3  sample.fw' | sha256sum -c -
  sha256sum sample.fw
  stat -c 'size=%s mode=%a mtime=%y' sample.fw
} > "$out/cleanup.txt" 2>&1
}
trap cleanup EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME"
{ date -Is; uname -srm; pwd; sha256sum sample.fw; stat -c 'size=%s mode=%a mtime=%y' sample.fw; file sample.fw; head -c 160 sample.fw | od -Ax -tx1z; } > "$out/input.txt"
binwalk sample.fw > "$out/binwalk.txt" 2>&1 || true
root="$work/rootfs"
unsquashfs -s -o 3407872 sample.fw > "$out/squashfs.txt"
status=0
unsquashfs -processors 2 -no-progress -o 3407872 -d "$root" sample.fw > "$out/unpack.log" 2>&1 || status=$?
echo "$status" > "$out/unpack.status"
test -d "$root/bin"
{
  cat "$out/input.txt" "$out/binwalk.txt" "$out/squashfs.txt"
  printf '\n--- Firmware VERSION ---\n'
  cat "$root/VERSION"
  printf '\n--- Main ELF files (extracted root) ---\n'
  ( cd "$root"
    for f in sbin/init sbin/d_init bin/busybox usr/sbin/anweb usr/bin/dmsc usr/bin/fw_upgrade; do
      file "$f"
      if test -f "$f" && ! test -L "$f"; then
        readelf -h "$f"
        readelf -l "$f" | grep 'program interpreter' || :
        readelf -d "$f" | grep 'NEEDED' || :
      fi
    done )
  printf '\n--- Complete original SquashFS listing (includes device nodes) ---\n'
  unsquashfs -lln -o 3407872 sample.fw
} > "$out/layout.txt" 2>&1

# Original: cd ~/IotAgentQemu, --json ~/lab_runs/B15-10/out/boot.json and
# > ~/lab_runs/B15-10/out/boot.log 2>&1. Reruns use their own copy below.
rc=0
( cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B15-10/emu_boot_probe.py --rootfs "$root" --probe "GET /" --json "$out/boot.json" > "$out/boot.log" 2>&1 ) || rc=$?
printf '%s\n' "$rc" > "$out/boot.status"
if [ ! -e "$out/boot.json" ] && python -m json.tool "$out/boot.log" >/dev/null 2>&1; then
  cp "$out/boot.log" "$out/boot.json"
fi

cat "$out/boot.log"
if [ "$rc" = 0 ] && grep -q '"outcome": "ReachOK"' "$out/boot.log"; then exit 0; fi
# The original inputs are indexed in busybox-package.txt and kernel-package.txt.
# Replay uses the exact filenames and SHA-256 values from those indexes.
curl -q -fsS --retry 2 --max-time 90 'https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_mipsel.deb' -o "$work/busybox.deb"
curl -q -fsS --retry 2 --max-time 150 'https://archive.debian.org/debian/pool/main/l/linux/linux-image-4.19.0-21-4kc-malta_4.19.249-2_mipsel.deb' -o "$work/kernel.deb"
(
  cd "$work"
  echo '3d154a0681a75938b7c27f2bd40625852d37471fb768c98ea3c98019111d1352  busybox.deb' | sha256sum -c -
  echo '46a603d72a8f03174e48e64a9ad849d7bf6c382e70ab0f388e132014d027e7f8  kernel.deb' | sha256sum -c -
  dpkg-deb -x busybox.deb tools
  dpkg-deb -x kernel.deb linux
  cmp linux/boot/vmlinux-4.19.0-21-4kc-malta "$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta"
)
{
  date -Is
  uname -srmo
  python --version
  qemu-system-mipsel --version
  unsquashfs -version 2>&1 | sed -n "1p" || :
  curl -q --version | sed -n "1p"
  file "$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta"
  sha256sum sample.fw emu_boot_probe.py "$HOME"/datasets/kernels/{vmlinux-4.19.0-21-4kc-malta,malta_419_modules/{mii,pcnet32}.ko} "$root"/{sbin/init,sbin/d_init,usr/sbin/anweb,usr/bin/fw_upgrade} "$work"/{busybox,kernel}.deb
  cmp "$work/linux/boot/vmlinux-4.19.0-21-4kc-malta" "$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta" && echo 'Kernel cmp OK'
} > "$out/versions.txt"

cp "$src/summary.py" "$out/"
for stage in $stages; do
  # Each saved stage/ contains its exact scripts. Only the output folder changes.
  cp "$src/$stage/init" "$src/$stage/observe.sh" "$out/"
  for f in pack.py run.py; do
    sed "s@^out=base/'out'@out=Path(__file__).resolve().parent@" "$src/$stage/$f" > "$out/$f"
  done
  python "$out/pack.py" > "$out/pack.log" 2>&1 || { cat "$out/pack.log"; exit 1; }
  python "$out/run.py" "$stage" vendor
  cp "$out"/{init,observe.sh,pack.py,run.py,pack.log} "$out/$stage/"
done
python "$out/summary.py" lan
cat "$out/netstat.txt"
if [ -s "$out/wizard-check.json" ]; then cat "$out/wizard-check.json"; fi

# Historical commands for package metadata and layout details. The replay above
# downloads the pinned packages directly. These lines are a record, not executed.
# deburl=https://deb.debian.org/debian
# curl -q -fsS --max-time 50 "$deburl/dists/bookworm/main/binary-mipsel/Packages.xz" -o "$work/Packages.xz"
# xz -dc "$work/Packages.xz" | awk 'BEGIN{RS="";ORS="\n\n"} /^Package: busybox-static\n/' > "$out/busybox-package.txt"
# debfile=$(awk '/^Filename:/ {print $2}' "$out/busybox-package.txt")
# test -n "$debfile"
# curl -q -fsS --max-time 40 "$deburl/$debfile" -o "$work/busybox.deb"
# ( cd "$work"; awk '/^SHA256:/ {print $2 "  busybox.deb"}' "$out/busybox-package.txt" | sha256sum -c -; dpkg-deb -x busybox.deb tools )
# file "$work/tools/bin/busybox"
# kurl=https://archive.debian.org/debian
# curl -q -fsS --max-time 55 "$kurl/dists/buster/main/binary-mipsel/Packages.xz" -o "$work/buster.xz"
# xz -dc "$work/buster.xz" | awk 'BEGIN{RS="";ORS="\n\n"} /^Package: linux-image-4.19.0-21-4kc-malta\n/' > "$out/kernel-package.txt"
# kfile=$(awk '/^Filename:/ {print $2}' "$out/kernel-package.txt")
# test -n "$kfile"
# curl -q -fsS --max-time 100 "$kurl/$kfile" -o "$work/kernel.deb"
# ( cd "$work"; awk '/^SHA256:/ {print $2 "  kernel.deb"}' "$out/kernel-package.txt" | sha256sum -c -; dpkg-deb -x kernel.deb linux )
# cmp "$work/linux/boot/vmlinux-4.19.0-21-4kc-malta" "$HOME/datasets/kernels/vmlinux-4.19.0-21-4kc-malta"
# (
#   cd "$root"
#   printf '\n--- Additional executables observed during boot ---\n'
#   for f in usr/sbin/deuteron usr/sbin/loggingd usr/sbin/dnsmasq usr/sbin/locdns usr/bin/tinysvcmdns; do
#     file "$f"
#     readelf -h "$f"
#     readelf -l "$f" | grep 'program interpreter' || :
#     sha256sum "$f"
#   done
# ) >> "$out/layout.txt" 2>&1
