#!/usr/bin/env bash
# On Tsinghua only. Re-running replaces the logs in out/.
set -eu -o pipefail
source "$HOME/lab_runs/B10-04/out/env.sh"
mkdir "$W"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
sha256sum sample.fw >out/sha256.before
date -Is >out/start.txt
pgrep -a qemu-system | awk '{print $1,$2}' >out/qemu.before || :
"$PY" emu_boot_probe.py --help >out/probe-help.txt 2>&1 || cat out/probe-help.txt
FW="$W/IPC_TVS_V2.7.24.bin"
unzip -p sample.fw IPC_TVS_V2.7.24.bin >"$FW"
{
  cat out/sha256.before
  file sample.fw
  unzip -l sample.fw
  sha256sum "$FW"
  file "$FW"
  od -Ax -tx1z -N256 "$FW"
  HOME="$W" binwalk "$FW"
} >out/layout.txt 2>&1
cat out/layout.txt

FW="$W/IPC_TVS_V2.7.24.bin"
dd if="$FW" of="$W/root.sq" iflag=skip_bytes,count_bytes skip=917512 count=2610621 status=none
"$PY" - <<'PY'
import lzma, pathlib
w=pathlib.Path('_work')
fw=(w/'IPC_TVS_V2.7.24.bin').read_bytes()
k=lzma.LZMADecompressor(lzma.FORMAT_ALONE).decompress(fw[72:917512])
(w/'kernel.bin').write_bytes(k)
PY
{
  file "$W/kernel.bin"
  strings "$W/kernel.bin" | grep -E 'Linux version|[Rr][Tt]28[08][0-9]|[Rr][Tt]3[0-9]{3}|Ralink|[Rr][Tt]53[0-9]{2}' | head -25 || :
  unsquashfs -s "$W/root.sq" || :
  7z l "$W/root.sq" | head -25 || :
} >out/extract.log 2>&1
cat out/extract.log

ROOT="$W/rootfs"
7z l -slt "$W/root.sq" >out/squashfs-list.txt
7z x -y -o"$ROOT" "$W/root.sq" >>out/extract.log 2>&1 || tail -30 out/extract.log
(
  cd "$ROOT"
  find . -printf '%M %s %p -> %l\n' | sort -k3
) >>out/layout.txt
ls -la "$ROOT"; tail -15 out/extract.log

"$PY" - <<'PY'
from pathlib import Path
r=Path('_work/rootfs').resolve()
for item in Path('out/squashfs-list.txt').read_text().split('----------\n',1)[1].strip().split('\n\n'):
    d=dict(line.split(' = ',1) for line in item.splitlines() if ' = ' in line)
    mode=d['Mode']
    f=r/d['Path']
    assert f.resolve().is_relative_to(r)
    if mode[0]=='l':
        dest=f.read_text()
        assert (f.parent/dest).resolve().is_relative_to(r)
        f.unlink()
        f.symlink_to(dest)
    elif mode[0] in 'bc':
        assert f.is_relative_to(r/'dev') and f.stat().st_size==0
        f.unlink()
    else:
        f.chmod(int(''.join('0' if a=='-' else '1' for a in mode[1:]),2))
PY
(
  cd "$ROOT"
  echo '---- Restored permissions and links, device placeholders omitted ----'
  find . -printf '%M %s %p -> %l\n' | sort -k3
  for f in bin/busybox bin/goahead bin/nvram_daemon bin/ralink_init bin/esndt_upnpsev etc_ro/web/cgi-bin/upload.cgi etc_ro/web/cgi-bin/upload_settings.cgi lib/ld-uClibc-0.9.28.so; do
    file "$f"
    readelf -h "$f"
    readelf -d "$f" | grep NEEDED || :
  done
  cat etc_ro/inittab etc_ro/rcS
) >>out/layout.txt
install -m 755 out/probe-qemu.sh "$IOT_QEMU_MIPSEL"
rc=0
(
  cd "$HOME/IotAgentQemu"
  "$HOME/.conda/envs/iotverify/bin/python" "$LAB/emu_boot_probe.py" --rootfs "$ROOT" --probe "GET /" --json "$O/boot.json" >"$O/boot.log" 2>&1
) || rc=$?
echo "$rc" >out/boot.rc
cat out/boot.log | head -c 2500 || :
