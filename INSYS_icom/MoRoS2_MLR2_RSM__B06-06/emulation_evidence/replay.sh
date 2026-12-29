#!/usr/bin/env bash
# 在 Tsinghua 上用已构建内核重放 Web 启动和未认证 GET /，结果进新的 out/replay-*。
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B06-06"
export LAB=$PWD PYTHONDONTWRITEBYTECODE=1
sha256sum -c out/sample.sha256 out/zImage-lab.sha256
mkdir _work
trap 'rm -rf -- "$LAB/_work"' EXIT
export TMPDIR="$LAB/_work/tmp" XDG_CONFIG_HOME="$LAB/_work/config" XDG_CACHE_HOME="$LAB/_work/cache"
mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME" _work/flash/lab
tag=replay-$(date +%Y%m%d-%H%M%S)
mkdir "out/$tag"
python - <<'PY'
import gzip,lzma,zipfile,zlib,struct
from pathlib import Path
w=Path('_work')
with zipfile.ZipFile('sample.fw') as z:
    k=z.read('system_MoRoS_2.12.22')
    data=z.read('data_MoRoS_2.12.22')[64:]
root=lzma.LZMADecompressor().decompress(gzip.decompress(k[64:])[0x336668:])
assert root.startswith(b'070701') and data.startswith(b'hsqs')
(w/'336668.raw').write_bytes(root)
(w/'flash/lab/system.uimg').write_bytes(k)
(w/'flash/lab/data.sq').write_bytes(data)
b=b'ethaddr=52:54:00:06:06:01\0eth1addr=52:54:00:06:06:02\0\0'.ljust(65532,b'\0')
(w/'flash/lab/env.bin').write_bytes(struct.pack('<I',zlib.crc32(b))+b)
PY
unsquashfs -processors 2 -d _work/data _work/flash/lab/data.sq >"out/$tag/unpack.log" 2>&1
curl -q -fsSL --max-time 60 --retry 2 'https://mirrors.tuna.tsinghua.edu.cn/debian/pool/main/b/busybox/busybox-static_1.35.0-4%2Bdeb12u1%2Bb1_armel.deb' -o _work/bb.deb
echo '061813bf602fdec8f81f07afd196a0e1b8ab0223fbbe9d7b4e003ee44130a60f  _work/bb.deb' | sha256sum -c -
dpkg-deb -x _work/bb.deb _work/bb
cp _work/bb/bin/busybox _work/flash/lab/
cp out/zImage-lab _work/zImage-lab
cp out/init-lab-tls.sh _work/flash/init-lab
cp out/observe.sh _work/flash/lab/observe
chmod 755 _work/flash/{init-lab,lab/observe}
(
 umask 077
 openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj '/CN=localhost' -addext 'subjectAltName=IP:127.0.0.1,IP:192.168.1.1' -keyout _work/key.pem -out _work/cert.pem 2>"out/$tag/test-cert.log"
 cat _work/cert.pem _work/key.pem >_work/flash/lab/test.pem
)
python out/pack.py _work/tls.cpio _work/flash
python out/run-tls.py "$tag"
sha256sum -c out/sample.sha256
python - "$tag" <<'PY'
import json,sys
from pathlib import Path
d=Path('out')/sys.argv[1]
r=json.loads((d/'run.json').read_text())
assert len(r['probes'])==6 and all(p['exit']==0 and '401 Unauthorized' in p['status'] for p in r['probes'])
assert r['qemu_exit']==0 and b'reboot: Power down' in (d/'console.log').read_bytes()
print(d,'OK')
PY
