#!/usr/bin/env bash
set -euo pipefail
cd "$BASE"
sha256sum sample.fw > "$OUT/sample.sha256"
grep -q '^03296859ac2deed86a54839b07d0c27137ea147280c0b6e0d08bc88ef64a1511 ' "$OUT/sample.sha256"
unzip -o sample.fw -d "$WORK" > "$OUT/extract.log" 2>&1
image="$WORK"/SPIP-V3.5.0-ST1-20260129-app/SPIP-V3.5.0-ST1-20260129-app.bin
{
  date -Is
  sha256sum sample.fw emu_boot_probe.py
  file sample.fw
  unzip -l sample.fw
  file "$image"
  od -Ax -tx1z -N64 "$image"
  HOME="$WORK/home" binwalk -B "$image"
  python - "$image" "$WORK/app.jffs2" <<'PY'
import sys, struct, pathlib
data=pathlib.Path(sys.argv[1]).read_bytes()
offset,addr,size=struct.unpack_from('>III',data,16)
print('DVFW',data[28:44].rstrip(b'\0'),'offset',offset,'address',hex(addr),'bytes',size)
assert data[:4]==b'DVFW' and offset+size==len(data) and data[offset:offset+2]==b'\x85\x19'
pathlib.Path(sys.argv[2]).write_bytes(data[offset:])
PY
  file "$WORK/app.jffs2"
  sha256sum "$image" "$WORK/app.jffs2"
  jefferson -d "$WORK/rootfs" "$WORK/app.jffs2" >>"$OUT/extract.log" 2>&1
  cd "$WORK/rootfs"
  printf '\n== JFFS2 files (relative to /app) ==\n'
  find . -printf '%M %9s %p %l\n' | LC_ALL=C sort -k3
  printf '\n== File types ==\n'
  file bin/* driver/*
  for app in bin/spk bin/fwupgrade bin/haveged; do
    echo "== $app =="
    sha256sum "$app"
    readelf -h "$app"
    readelf -l "$app" | grep 'Requesting program interpreter'
    readelf -d "$app" | grep NEEDED
    readelf -A "$app"
  done
  for m in driver/*.ko; do echo "== $m =="; strings "$m" | grep '^vermagic='; done
  echo '== etc/rc.local =='; cat etc/rc.local
  echo '== driver/load_modules_FH8852.sh =='; cat driver/load_modules_FH8852.sh
} >"$OUT/layout.txt" 2>&1
