#!/usr/bin/env bash
# Download the 7 pinned third-party runtime packages needed for the compatibility overlay
# (the firmware is a partial update and ships no libc / loader).  Hashes are pinned.
# Usage: bash fetch_runtime.sh <cache_dir>
set -euo pipefail
dst=$1
mkdir -p "$dst"
cd "$dst"
base=https://archive.openwrt.org/chaos_calmer/15.05.1/kirkwood/generic/packages/base
while read -r hash f; do
  if [[ ! -s "$f" ]]; then
    if [[ "$f" == bb.deb ]]; then
      url='https://deb.debian.org/debian/pool/main/b/busybox/busybox-static_1.35.0-4+deb12u1+b1_armel.deb'
    else
      url="$base/$f"
    fi
    curl -q -fsSL --retry 2 --connect-timeout 10 --max-time 120 "$url" -o "$f"
  fi
done <<'EOF'
061813bf602fdec8f81f07afd196a0e1b8ab0223fbbe9d7b4e003ee44130a60f  bb.deb
cab3b1d7244870289c03095ca574758074d4f7e54dfe03e57d1e0c110637c5f0  libc_0.9.33.2-1_kirkwood.ipk
d1338e5ba7cee0e88ad384c200fb541fbb1573deb5cb67491ff3275415a22e6c  libgcc_4.8-linaro-1_kirkwood.ipk
f61e8dda99b377c5e65aa0325a448a39fd95f12fc34648af8cff87566f0c76b0  libopenssl_1.0.2g-1_kirkwood.ipk
1ae4929ed43caf46eb6786bac45dec172bf7e653beea567b243466196313576e  libpthread_0.9.33.2-1_kirkwood.ipk
c2e6a779a092d121deb739c3c04102bb016d2fb36a572d91a824b69701696014  librt_0.9.33.2-1_kirkwood.ipk
9bf1f65bc1c31bbc3dd9a99c353bb34cae5923f58c01df6a002d5728cf816534  zlib_1.2.8-1_kirkwood.ipk
EOF
sha256sum -c - <<'EOF'
061813bf602fdec8f81f07afd196a0e1b8ab0223fbbe9d7b4e003ee44130a60f  bb.deb
cab3b1d7244870289c03095ca574758074d4f7e54dfe03e57d1e0c110637c5f0  libc_0.9.33.2-1_kirkwood.ipk
d1338e5ba7cee0e88ad384c200fb541fbb1573deb5cb67491ff3275415a22e6c  libgcc_4.8-linaro-1_kirkwood.ipk
f61e8dda99b377c5e65aa0325a448a39fd95f12fc34648af8cff87566f0c76b0  libopenssl_1.0.2g-1_kirkwood.ipk
1ae4929ed43caf46eb6786bac45dec172bf7e653beea567b243466196313576e  libpthread_0.9.33.2-1_kirkwood.ipk
c2e6a779a092d121deb739c3c04102bb016d2fb36a572d91a824b69701696014  librt_0.9.33.2-1_kirkwood.ipk
9bf1f65bc1c31bbc3dd9a99c353bb34cae5923f58c01df6a002d5728cf816534  zlib_1.2.8-1_kirkwood.ipk
EOF
ls -l "$dst"
