#!/bin/bash
set -euo pipefail
cd "$BASE"
sha256sum -c "$BASE/out/sample.sha256"
sha256sum sample.fw > "$O/sample.sha256"
python emu_boot_probe.py --help >"$O/tool-help.txt" 2>&1
mkdir -p "$W/input" "$W/inner" "$W/rootfs"
7z l sample.fw >"$O/zip.txt"
7z x -o"$W/input" sample.fw >"$O/extract.log"
img="$W/input/TEG-3102WS_fw_v1.00.14.imag"
HOME="$W" binwalk "$img" >"$O/binwalk.txt" 2>&1
tail -c +65 "$img" | tar -tvf - > "$O/tar.txt"
tail -c +65 "$img" | tar -xf - --no-same-owner --no-same-permissions -C "$W/inner"
bix="$W/inner/image/series_vmlinux.bix"
HOME="$W" binwalk "$bix" > "$O/binwalk-bix.txt" 2>&1
tail -c +65 "$bix" | xz --format=lzma -dc > "$W/vmlinux.raw"
HOME="$W" binwalk "$W/vmlinux.raw" > "$O/binwalk-raw.txt" 2>&1
python - <<'GZIP_CPIO'
import os,zlib
from pathlib import Path
w=Path(os.environ['W'])
b=(w/'vmlinux.raw').read_bytes()[4303080:]
d=zlib.decompressobj(31)
o=d.decompress(b)
assert d.eof and len(o)==80947200 and o.startswith(b'070701')
(w/'init.cpio').write_bytes(o)
GZIP_CPIO
cpio -itv <"$W/init.cpio" >"$O/cpio-list.txt" 2>>"$O/extract.log"
# Only the host inspection directory excludes dev/*, the VM uses the complete archive.
(cd "$W/rootfs" && cpio -idm --no-absolute-filenames --no-preserve-owner --nonmatching 'dev/*' < ../init.cpio) >>"$O/extract.log" 2>&1
{
  cat "$O"/{sample.sha256,zip.txt,binwalk.txt,tar.txt,binwalk-bix.txt,binwalk-raw.txt}
  echo '== Kernel and initramfs =='
  file "$W"/{vmlinux.raw,init.cpio}
  strings "$W/vmlinux.raw" | grep '^Linux version '
  sha256sum "$bix" "$W"/{vmlinux.raw,init.cpio}
  echo '== Firmware programs (rootfs) =='
  cd "$W/rootfs"
  ls -l init sbin bin/init
  for f in bin/Mercury.snos bin/busybox bin/uhttpd bin/ubusd www/cgi-bin/data.cgi bin/diag bin/wtp; do
    file "$f"; readelf -h "$f"; readelf -d "$f" | grep NEEDED || true
  done
  echo '== Original newc contents, including devices =='
  cat "$O/cpio-list.txt"
} > "$O/layout.txt"

