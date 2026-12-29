#!/usr/bin/env bash
set -euo pipefail
base=https://mirrors.tuna.tsinghua.edu.cn/ubuntu-ports
mkdir -p "$W"/{ubuntu,gnupg,tools}
cd "$W/ubuntu"
echo "Mirror $base (Ubuntu noble main arm64)"
curl -q -fsSL --retry 2 --max-time 40 "$base/dists/noble/InRelease" -o InRelease
gpgv --homedir "$W/gnupg" --keyring /usr/share/keyrings/ubuntu-archive-keyring.gpg InRelease
curl -q -fsSL --retry 2 --max-time 60 "$base/dists/noble/main/binary-arm64/Packages.xz" -o Packages.xz
awk 'length($1)==64 && $3=="main/binary-arm64/Packages.xz" {print $1 "  Packages.xz"}' InRelease | sha256sum -c -
xz -dc Packages.xz | awk 'BEGIN{RS="";FS="\n"} $1~/^Package: (linux-image-6.8.0-31-generic|linux-modules-6.8.0-31-generic|busybox-static|libc6)$/ {for(i=1;i<=NF;i++) {if($i~/^Filename: /)f=substr($i,11);if($i~/^SHA256: /)h=substr($i,9)} print h,f}' > "$O/ubuntu-files.txt"
test "$(wc -l < "$O/ubuntu-files.txt")" = 4
while read -r h path; do
  f="${path##*/}"
  echo "$base/$path"
  curl -q -fsSL --retry 2 --max-time 240 "$base/$path" -o "$f"
  echo "$h  $f" | sha256sum -c -
  dpkg-deb -x "$f" "$W/tools"
done < "$O/ubuntu-files.txt"
cd "$W/tools"
file boot/vmlinuz* usr/bin/busybox
grep -E '^CONFIG_(VIRTIO_NET|VIRTIO|VIRTIO_MMIO|NET_FAILOVER|FAILOVER|DEVTMPFS|BLK_DEV_INITRD|RD_GZIP|VIRTIO_PCI|SERIAL_AMBA_PL011_CONSOLE)=' boot/config-*
