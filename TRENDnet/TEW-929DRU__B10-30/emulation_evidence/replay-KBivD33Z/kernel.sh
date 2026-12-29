#!/usr/bin/env bash
set -eu
cd "$W"
url=https://mirrors.tuna.tsinghua.edu.cn/debian/dists/bookworm/main/installer-arm64/current/images
echo "$url" 
curl -qfsSL --max-time 45 --retry 2 "$url/SHA256SUMS" -o SHA256SUMS
grep -E ' netboot/debian-installer/arm64/(linux|initrd.gz)$| \./netboot/debian-installer/arm64/(linux|initrd.gz)$' SHA256SUMS | sed 's| .*/|  |' > debian.sha256
cat debian.sha256
test "$(wc -l < debian.sha256)" = 2
for item in linux initrd.gz; do
 curl -qfsSL --max-time 120 --retry 2 "$url/netboot/debian-installer/arm64/$item" -o "$item"
done
sha256sum -c debian.sha256
file linux initrd.gz
mkdir -p di; cd di
gzip -dc ../initrd.gz | cpio --no-absolute-filenames -id --quiet 'lib/modules/*' 'usr/lib/modules/*' 
