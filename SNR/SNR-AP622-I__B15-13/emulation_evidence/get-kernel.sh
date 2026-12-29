#!/usr/bin/env bash
set -euo pipefail
cd "$HOME/lab_runs/B15-13"
O=${RUN_DIR:-$PWD/out}
mkdir -p _work/debian
cd _work/debian
url=https://deb.debian.org/debian/dists/bookworm/main/installer-arm64/current/images
fetch() { curl -q -fLsS --max-time 180 --retry 2 "$url/$1" -o "$2"; }
p=netboot/debian-installer/arm64
fetch SHA256SUMS SHA256SUMS
for f in linux initrd.gz; do
  grep "/$p/$f$" SHA256SUMS | sed "s|  .*|  $f|" > "$f.sha256"
  if ! test -s "$f" || ! sha256sum --status -c "$f.sha256" 2>/dev/null; then fetch "$p/$f" "$f"; fi
  sha256sum -c "$f.sha256"
done
cat linux.sha256 initrd.gz.sha256 > "$O/debian.sha256"
file linux initrd.gz
gzip -dc initrd.gz | cpio -it --quiet | grep -E '/(virtio(_mmio|_pci|_ring|_net|_rng)?|net_failover|failover|e1000|e1000e|8139cp|virtio_pci_.*)\.ko|modules.dep$' 
