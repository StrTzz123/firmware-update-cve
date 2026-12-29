#!/usr/bin/env bash
set -euo pipefail
cd "$WORK"
# Test-only device state. Keys and generated overlays stay in _work.
export RANDFILE="$WORK/.rnd"
openssl req -new -newkey rsa:2048 -x509 -nodes -days 2 -subj /CN=ebw-lab.invalid \
  -addext subjectAltName=IP:192.168.1.1 -keyout leaf.key -out leaf.crt 2> "$OUT/test-cert.log"
openssl x509 -in leaf.crt -noout -subject -dates -fingerprint -sha256 >> "$OUT/test-cert.log"
python - <<'PY'
from pathlib import Path
import struct,zlib
lab=Path('overlay/lab')
tls=Path('leaf.crt').read_bytes()+Path('leaf.key').read_bytes()
(lab/'lab.pem').write_bytes(tls.ljust(65536,b'\n'))
env=b'RSMALL=1\0NAND=0\0ethaddr=52:54:00:06:07:01\0\0'.ljust(65532,b'\0')
(lab/'env.bin').write_bytes(struct.pack('<I',zlib.crc32(env))+env)
PY
chmod 600 overlay/lab/lab.pem
bash "$OUT/pack.sh"
