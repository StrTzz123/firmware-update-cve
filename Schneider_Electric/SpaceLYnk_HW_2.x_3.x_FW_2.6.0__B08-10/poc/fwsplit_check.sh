#!/bin/sh
# B08-10 - Level 2 (qemu-user) check: run the vendor's own /sbin/fwsplit (ARM hard-float, musl)
# on the stock image, a forged image and two malformed ones, using exactly the pipeline of
# check_image() in /lib/upgrade/common.sh:  fwsplit <img> data <header> | gunzip -t
# usage: fwsplit_check.sh <extracted rootfs> <stock .img> <forged .img> [work dir]
set -u
R=$1; IMG=$2; FORGED=$3; T=${4:-/tmp}
FW="qemu-arm -L $R $R/sbin/fwsplit"
echo "# vendor fwsplit under qemu-arm ($($FW 2>&1 | head -1))"
echo "# check_image() pipeline: fwsplit <img> data \"\$(cat /lib/upgrade/header)\" | gunzip -t"
for f in "$IMG" "$FORGED"; do
  echo "--- $(basename "$f") ($(stat -c %s "$f") bytes, header '$(head -c 12 "$f")')"
  printf '    kernel segment bytes : '; $FW "$f" kernel SLX6 | wc -c
  printf '    kernel first bytes   : '; $FW "$f" kernel SLX6 | head -c 48 | tr '\n' ' '; echo
  $FW "$f" data SLX6 2>/dev/null | gzip -t 2>/dev/null; echo "    data | gzip -t       : rc=$? (0 = accepted)"
done
# malformed images: (a) well-formed but under the 2 MiB size gate, (b) wrong 4-byte magic
python3 -I - "$T" <<'EOF'
import gzip, io, sys, tarfile
from pathlib import Path
t = Path(sys.argv[1])
buf = io.BytesIO()
with tarfile.open(fileobj=buf, mode="w") as tf:
    data = b"hello\n"; ti = tarfile.TarInfo("./hello"); ti.size = len(data)
    tf.addfile(ti, io.BytesIO(data))
(t / "small.img").write_bytes(b"SLX6" + b"     128" + b"K" * 128 + gzip.compress(buf.getvalue(), mtime=0))
(t / "badmagic.img").write_bytes(b"SLX7" + Path(sys.argv[1], "x").read_bytes()[:0] if False else b"SLX7")
stock = Path(sys.argv[1]).read_bytes() if False else None
EOF
# (b) stock image with a different magic: copy the forged image and patch the first 4 bytes
python3 -I -c "import sys; d=bytearray(open(sys.argv[1],'rb').read()); d[:4]=b'SLX7'; open(sys.argv[2],'wb').write(d)" "$FORGED" "$T/badmagic.img"
for f in "$T/small.img" "$T/badmagic.img"; do
  echo "--- $(basename "$f") ($(stat -c %s "$f") bytes, header '$(head -c 12 "$f" | tr -c '[:print:]' '.')')"
  $FW "$f" data SLX6 2>&1 | gzip -t 2>/dev/null; echo "    data | gzip -t       : rc=$? (non-zero = rejected)"
done
