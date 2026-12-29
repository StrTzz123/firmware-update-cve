#!/bin/bash
# On Tsinghua: bash ~/lab_runs/B16-27/out/commands.sh
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-27"
LAB=$PWD
W=$LAB/_work
CODE=$LAB/out/scripts
PY=$HOME/.conda/envs/iotverify/bin/python
KDIR=$HOME/datasets/kernels/mipseb
Q=$HOME/IotAgentQemu
export LC_ALL=C PYTHONDONTWRITEBYTECODE=1 TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache
export GOCACHE=$W/gocache GOTMPDIR=$TMPDIR GOTELEMETRY=off
ulimit -c 0
umask 077
mkdir "$W"  # Do not take over an existing working directory.
OUT=$(mktemp -d "$LAB/out/replay.XXXXXXXX")
echo "Output: $OUT"
cleanup() {
  cd "$LAB"
  find "$W" -type d -exec chmod u+rwx {} \;
  rm -rf -- "$W"
  { date -u; sha256sum -c "$OUT/sample.sha256"; test ! -e "$W" && echo "_work removed"
    pgrep -a qemu-system | awk -v lab="$LAB" 'index($0,lab) || /B16-27-v[12]|B16-27-raw[12]/ { print; next } {print $1, $2, "[other job]"}' || echo "pgrep -a qemu-system: no match"
  } | tee "$OUT/cleanup.txt"
}
trap cleanup EXIT
mkdir -p "$W"/{tmp,cache,zip}
printf '%s  sample.fw\n' 853be9ca9b1dff90439368608c7f60490e2e7f9b4021ebd9dd2d14d37c8129f1 > "$OUT/sample.sha256"
sha256sum -c "$OUT/sample.sha256"
{ date -u; uname -ms; pwd; qemu-system-mips -version; qemu-system-mips -M help
  "$PY" --version; sha256sum emu_boot_probe.py "$KDIR"/{vmlinux-4.19.0-21-4kc-malta,modules/*.ko}
  pgrep -a qemu-system | awk '{print $1,$2,"[other job]"}' || echo "pgrep -a qemu-system: no match"
} > "$OUT/environment.txt" 2>&1
(cd "$Q"; "$PY" "$LAB/emu_boot_probe.py" --help) > "$OUT/probe-help.txt" 2>&1
unzip -q -n sample.fw -d "$W/zip"
{ file sample.fw; sha256sum sample.fw; unzip -Z -l sample.fw
  cd "$W/zip"; sha256sum ./*.hex; head -10 ./*.txt
  for img in *.hex; do file "$img"; od -Ax -N 160 -tx1z "$img"; done
  binwalk ./*.hex
} > "$OUT/layout.txt" 2>&1
cd "$W"
for v in 2 1; do
  if [[ $v = 2 ]]; then
    img=zip/TRENDNET-2-10-024-FW.hex; off=936416; gz=128; size=11160864
  else
    img=zip/TEG-524WS-1-10-026-ALL.hex; off=1281744; gz=345552; size=9405724
  fi
  "$PY" - "$img" "$v" "$off" "$gz" "$size" >> "$OUT/layout.txt" <<'PY'
import sys,pathlib,zlib,re
img,v,off,gz,size=sys.argv[1:]
data=pathlib.Path(img).read_bytes()
k=zlib.decompress(data[int(gz):],31)
s=data[int(off):int(off)+int(size)]
assert s[:4]==b'sqsh' and len(s)==int(size)
print('\n--- root'+v,img,'gzip offset',gz,'squashfs offset',off,'size',size,'---')
print('raw kernel bytes',len(k),re.search(rb'Linux version [^\0\n]+',k)[0].decode())
print('kernel header:',data[int(gz)-64:int(gz)].hex(' '))
pathlib.Path(v+'.kernel').write_bytes(k)
pathlib.Path(v+'.sq').write_bytes(s)
PY
  rc=0
  unsquashfs -p 2 -no-progress -d "root$v" "$v.sq" > "$OUT/unsquashfs-$v.log" 2>&1 || rc=$?
  echo "unsquashfs exit=$rc" >> "$OUT/unsquashfs-$v.log"
  test "$rc" = 0 || test "$rc" = 2
  unsquashfs -lln "$v.sq" > "$v.list" 2>> "$OUT/unsquashfs-$v.log"
  { file "$v.sq" "$v.kernel"; unsquashfs -s "$v.sq"
    cd "root$v"; cat etc/version etc/inittab etc/rc
    file bin/busybox usr/bin/ISS.exe lib/modules/2.6.19/kernel/drivers/net/switch/rtcore/rtcore.ko
    sha256sum bin/busybox usr/bin/ISS.exe
    readelf -h bin/busybox usr/bin/ISS.exe
    readelf -d usr/bin/ISS.exe | grep NEEDED
    printf '\nOriginal filesystem listing (including device nodes)\n'
    cat "../$v.list"
    cd "$W"
  } >> "$OUT/layout.txt" 2>&1
done
cd "$LAB"

# First run on the extracted trees, then retry after granting traversal on the temporary directories only.
probe_both() {
for v in 2 1; do
  dest=$OUT
  if [[ $v = 1 ]]; then dest=$OUT/v1; mkdir -p "$dest"; fi
  rc=0
  (cd "$Q" && "$PY" "$LAB/emu_boot_probe.py" --rootfs "$W/root$v" --probe "GET /" --json "$dest/boot.json") > "$dest/boot.log" 2>&1 || rc=$?
  printf 'exit=%s\n' "$rc" > "$dest/boot.status"
  if ! test -f "$dest/boot.json" && "$PY" -m json.tool "$dest/boot.log" >/dev/null 2>&1; then
    cp "$dest/boot.log" "$dest/boot.json"
    echo "boot.json copied verbatim from stdout (early return)" >> "$dest/boot.status"
  fi
  cat "$dest"/boot.{status,log}
done
}
probe_both
for v in 2 1; do
  dest=$OUT
  if [[ $v = 1 ]]; then dest=$OUT/v1; fi
  mv "$dest/boot.log" "$dest/boot-permission.log"
  mv "$dest/boot.status" "$dest/boot-permission.status"
  find "$W/root$v" -type d -exec chmod u+rx {} \;
done
probe_both
run_vm() {
  "$PY" "$CODE/run_vm.py" "$W" "$1" "$KDIR" "$OUT$2" "$3" "$4"
}

# Keep diagnostic failures separate from the final, root-mode-preserving boots.
GOFLAGS='' GOENV=off GOPATH="$W/gopath" GOMAXPROCS=3 GOTOOLCHAIN=local GO111MODULE=off GOPROXY=off GOOS=linux GOARCH=mips GOMIPS=softfloat CGO_ENABLED=0 \
 go build -trimpath -ldflags="-s -w" -o "$W/start" "$CODE/initial.go"
file "$W/start"
for v in 2 1; do
  "$PY" "$CODE/initialrd.py" "$W" "$v" "$KDIR"
  gzip -dc "$W/$v.cpio.gz" | cpio -it --quiet | wc -l
  sha256sum "$W/$v.cpio.gz" "$W/$v.kernel" "$W/$v.elf"
done > "$OUT/build.log"
run_vm 2 /first malta 39
GOFLAGS='' GOENV=off GOPATH="$W/gopath" GOMAXPROCS=3 GOTOOLCHAIN=local GO111MODULE=off GOPROXY=off GOOS=linux GOARCH=mips GOMIPS=softfloat CGO_ENABLED=0 \
 go build -trimpath -ldflags="-s -w" -o "$W/start" "$CODE/diag.go"
file "$W/start"
"$PY" "$CODE/initialrd.py" "$W" 2 "$KDIR"
run_vm 2 /diag malta 22
run_vm 2 /vendor vendor 13
run_vm 1 /v1/vendor vendor 13

# Final initramfs includes the original / directory metadata and an unmodified /init, etc/inittab and etc/rc.
GOFLAGS='' GOENV=off GOPATH="$W/gopath" GOMAXPROCS=3 GOTOOLCHAIN=local GO111MODULE=off GOPROXY=off GOOS=linux GOARCH=mips GOMIPS=softfloat CGO_ENABLED=0 \
 go build -trimpath -ldflags="-s -w" -o "$W/start" "$CODE/start.go"
file "$W/start"
for v in 2 1; do
  "$PY" "$CODE/mkinitrd.py" "$W" "$v" "$KDIR"
  gzip -dc "$W/$v.cpio.gz" | cpio -it --quiet | wc -l
  sha256sum "$W/$v.cpio.gz" "$W/$v.kernel" "$W/$v.elf"
done > "$OUT/initramfs.log"
for v in 2 1; do
  echo "=== $v ==="
  strings "$W/$v.kernel" | grep -E '^(RTL83[0-9]{2}|console=ttyS0|.*root=/dev/mtdblock)'
  od -Ax -N 32 -tx1 -j 8192 "$W/$v.kernel"
  od -Ax -N 32 -tx1 -j $((0x224000)) "$W/$v.kernel"
  readelf -l "$W/$v.elf"
  strings "$W/root$v/lib/modules/2.6.19/kernel/drivers/net/switch/rtcore/rtcore.ko" | grep '^vermagic='
done > "$OUT/kernel-info.txt"
"$PY" - "$W" > "$OUT/image-check.txt" <<'PY'
from pathlib import Path
import sys,stat,gzip,os
w=Path(sys.argv[1])
for v in '21':
    tree=w/('root'+v)
    rows=(w/(v+'.list')).read_text().splitlines()
    buf=gzip.decompress((w/(v+'.cpio.gz')).read_bytes())
    p=0; items={}
    while True:
        assert buf[p:p+6]==b'070701'
        h=[int(buf[i:i+8],16) for i in range(p+6,p+110,8)]
        name=buf[p+110:p+109+h[11]].decode()
        if name=='TRAILER!!!': break
        p=(p+110+h[11]+3)&~3
        items[name]=(h,buf[p:p+h[6]])
        p=(p+h[6]+3)&~3
    counts={}
    for line in rows:
        left,_,tail=line.partition(' squashfs-root')
        perm,owner,*more=left.split()
        rel=tail[1:].split(' -> ')[0] or '.'
        h,data=items.pop(rel)
        assert stat.filemode(h[1])==perm and h[2:4]==list(map(int,owner.split('/')))
        typ=perm[0]
        counts[typ]=counts.get(typ,0)+1
        if typ=='-':
            assert (tree/rel).read_bytes()==data
        elif typ=='l':
            assert os.fsencode(os.readlink(tree/rel))==data
        elif typ in 'cb':
            assert h[9:11]==list(map(int,''.join(more[:-2]).split(',')))
    assert set(items)=={'lab','lab/start','lab/pcnet32.ko','lab/mii.ko'}
    print('root'+v,'PASS',len(rows),'entries',counts,'extras',sorted(items))
    print('All contents, link targets, file modes, uid/gid and device numbers checked. Archive times set to 0.')
PY
run_vm 2 "" malta 72
run_vm 1 /v1 malta 42
"$PY" "$CODE/direct.py" "$W" 2 "$OUT/vendor/direct"
"$PY" "$CODE/direct.py" "$W" 1 "$OUT/v1/vendor/direct"

# Boot-only diagnostics. Instrument /etc/rc in a second in-memory archive,
# without modifying the extracted rc, ISS.exe or the original run logs.
for pair in '2 /rc-trace' '1 /v1/rc-trace'; do
  read -r v sub <<< "$pair"
  mkdir -p "$W/trace$v/etc" "$OUT$sub"
  "$PY" - "$W/root$v/etc/rc" "$W/trace$v/etc/rc" <<'PY'
import pathlib,sys
src,dst=map(pathlib.Path,sys.argv[1:])
rc=src.read_bytes()
assert rc.count(b'\t./ISS.exe\n')==1
dst.write_bytes(rc.replace(b'\t./ISS.exe\n',b'''	/bin/ls -l /dev/rtcore /dev/mtdblock7
	/bin/cat /proc/devices /proc/partitions
	echo "[lab] starting /usr/bin/ISS.exe"
	./ISS.exe
	app_rc=$?
	echo "[lab] /usr/bin/ISS.exe exit=$app_rc"
'''))
dst.chmod(0o755)
PY
  diff -u "$W/root$v/etc/rc" "$W/trace$v/etc/rc" > "$OUT$sub/rc.diff" || test "$?" = 1
  mv "$W/$v.cpio.gz" "$W/$v.clean.gz"
  ( gzip -dc "$W/$v.clean.gz"
    cd "$W/trace$v"; printf 'etc/rc\n' | cpio -o -H newc --owner=0:0 --quiet
  ) | gzip -2n > "$W/$v.cpio.gz"
  run_vm "$v" "$sub" malta 18
  mv "$W/$v.clean.gz" "$W/$v.cpio.gz"
done

"$PY" "$CODE/record_runs.py" "$OUT"
