#!/usr/bin/env bash
# Remote replay on Tsinghua. Call via ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B03-08/out/commands.sh'.
# Replays write their own out/replay-* subdirectory to preserve the original measurements.
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B03-08" || exit 1
set -euo pipefail
D="$PWD"
W="$D/_work"
O="$D/out"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" XDG_STATE_HOME="$W/state" GOCACHE="$W/go-cache" GOTMPDIR="$W/tmp" GOTELEMETRY=off
export PYTHONDONTWRITEBYTECODE=1 LC_ALL=C
umask 077
src="$O"
O=$(mktemp -d "$src/replay-XXXXXXXX") || exit 1
echo "Capture directory $O"
cp "$src"/{early.go,malta.py,report.py} "$O/"
sha256sum -c "$src/before.sha256"
if pgrep -a qemu-system | grep -F "$D/"; then echo 'Already running'; exit 1; fi
# Do not signal unrelated QEMU processes. The probe closes its own child and malta.py waits for each Popen.
finish_run() {
  local rc=$?
  trap - EXIT
  set +e
  local matches
  matches=$(pgrep -a qemu-system | grep -F "$D/" || :)
  {
    date -Is
    echo 'pgrep -a qemu-system (filtered for B03-08 paths)'
    if [[ -n "$matches" ]]; then
      echo "$matches"
      echo "This run is still active. Keeping the work directory for the running guest."
      rc=1
    else
      echo 'No matching QEMU process'
      if [[ "$W" == "$HOME/lab_runs/B03-08/_work" && ! -L "$W" ]]; then
        rm -rf -- "$W" || rc=1
      else
        rc=1
      fi
    fi
    if [[ ! -e "$W" ]]; then echo '_work removed'; else echo '_work still exists'; rc=1; fi
    sha256sum sample.fw > "$O/after.sha256"
    sha256sum -c "$O/before.sha256" || rc=1
    echo "exit=$rc"
  } > "$O/cleanup.txt" 2>&1
  cat "$O/cleanup.txt"
  exit "$rc"
}


# 1. Read the supplied probe and unpack ZIP, BIX, kernel gzip, cpio and both nested filesystems.
mkdir -p "$O"
mkdir "$W"
trap finish_run EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME"
~/.conda/envs/iotverify/bin/python emu_boot_probe.py --help > "$O/probe-help.txt"
sha256sum sample.fw > "$O/before.sha256"
{ date -Is; uname -sm; file sample.fw; cat "$O/before.sha256"; unzip -l sample.fw; } > "$O/layout.txt"
unzip -q sample.fw -d "$W/archive"
bix=("$W"/archive/*/*.bix)
test "${#bix[@]}" = 1
B="${bix[0]}"
{ file "$B"; sha256sum "$B"; od -Ax -tx1z -N 128 "$B"; HOME="$W" binwalk "$B"; } >> "$O/layout.txt" 2>&1

python - "$B" "$W/vmlinux_org.bin" "$W/trailer.bin" >> "$O/layout.txt" <<'PY'
import zlib,sys,pathlib
img,linux,rest=map(pathlib.Path,sys.argv[1:])
z=zlib.decompressobj(31)
kernel=z.decompress(img.read_bytes()[64:])+z.flush()
assert z.eof
linux.write_bytes(kernel)
rest.write_bytes(z.unused_data)
print("gzip stream complete, decompressed bytes", len(kernel), "trailing data at BIX offset",img.stat().st_size-len(z.unused_data), "length",len(z.unused_data))
PY
{ file "$W/vmlinux_org.bin" "$W/trailer.bin"; HOME="$W" binwalk "$W/vmlinux_org.bin" "$W/trailer.bin"; } >> "$O/layout.txt" 2>&1
python - "$W" >> "$O/layout.txt" <<'PY'
from pathlib import Path
import zlib,sys
w=Path(sys.argv[1])
data=(w/'vmlinux_org.bin').read_bytes()
z=zlib.decompressobj(31)
root=z.decompress(data[0x28a000:])+z.flush()
assert z.eof
print('inner gzip @0x28a000, length',len(data)-0x28a000-len(z.unused_data),'expanded',len(root),'remaining',len(z.unused_data))
(w/'inner.img').write_bytes(root)
(w/'after.img').write_bytes(z.unused_data)
PY
{ file "$W/inner.img" "$W/after.img"; od -Ax -tx1z -N 96 "$W/inner.img"; od -Ax -tx1z -N 64 "$W/after.img"; } >> "$O/layout.txt"
R="$W/rootfs"
mkdir "$R"
cpio -itv < "$W/inner.img" >> "$O/layout.txt" 2> "$O/cpio-count.log"
python - "$W/inner.img" "$R" >> "$O/layout.txt" <<'PY'
import sys,stat,os
from pathlib import Path
buf=Path(sys.argv[1]).read_bytes()
r=Path(sys.argv[2])
i=n=0
while i+110<=len(buf):
    assert buf[i:i+6]==b'070701'
    ino,m,uid,gid,links,mt,size,dm,dn,maj,min_,nl,_=[int(buf[j:j+8],16) for j in range(i+6,i+110,8)]
    name=buf[i+110:i+110+nl-1].decode().lstrip('/')
    a=(i+110+nl+3)&~3
    body=buf[a:a+size]
    i=(a+size+3)&~3
    if name=='TRAILER!!!': break
    p=r/name
    assert '..' not in p.parts and p.parent.resolve().is_relative_to(r) and not p.is_symlink()
    if stat.S_ISDIR(m): p.mkdir(exist_ok=True)
    elif stat.S_ISREG(m):
        p.write_bytes(body)
        p.chmod((m&0o777)|0o600)
    elif stat.S_ISLNK(m): p.symlink_to(body.rstrip(b'\0').decode())
    else: n+=1
print('Excluded special files from host extraction:',n)
PY
{ for f in "$R"/*.img; do file "$f"; od -Ax -tx1z -N 64 "$f"; unsquashfs -s "$f" || :; done; file "$R/bin/busybox"; readelf -h "$R/bin/busybox"; cat "$R/etc/inittab" "$R/etc/rc"; } >> "$O/layout.txt" 2>&1

for name in sqfs modsqfs; do
    img="$W/$name.sqfs"
    { printf 'sqsh'; tail -c +5 "$R/$name.img"; } > "$img"
    { echo "=== $name on copy with sqsh magic ==="; unsquashfs -s "$img" || :; HOME="$W" 7z l -tsquashfs "$img" || :; } >> "$O/squash.log" 2>&1
done
{ unsquashfs -ll "$W/sqfs.sqfs" || :; } >> "$O/squash.log" 2>&1
cat > "$W/mixed.c" <<'CC'
#include <stddef.h>
#include <stdint.h>
#include <lzma.h>
#include <zlib.h>
/* For this unpack only. The two big-endian SquashFS images mix LZMA-alone and zlib blocks. */
int uncompress(Bytef *out, uLongf *outsize, const Bytef *in, uLong n)
{
    if (n < 13 || in[0] != 0x5d) return uncompress2(out,outsize,in,&n);
    lzma_stream s=LZMA_STREAM_INIT;
    if(lzma_alone_decoder(&s, 64ULL<<20)!=LZMA_OK) return Z_MEM_ERROR;
    s.next_in=in; s.avail_in=n; s.next_out=out; s.avail_out=*outsize;
    lzma_ret res=lzma_code(&s,LZMA_FINISH);
    *outsize=s.total_out;
    lzma_end(&s);
    return res==LZMA_STREAM_END ? Z_OK : Z_DATA_ERROR;
}
CC
gcc -shared -fPIC -O2 "$W/mixed.c" -llzma -lz -o "$W/mixed.so"
for name in sqfs modsqfs; do
    rmdir "$R/$name"
    LD_PRELOAD="$W/mixed.so" unsquashfs -no-xattrs -processors 2 -no-progress -d "$R/$name" "$W/$name.sqfs" >> "$O/squash.log" 2>&1
done
{ cd "$R"
  echo "=== rootfs including expanded /sqfs and /modsqfs ==="
  find . -printf '%M %9s %p %l\n' | sort -k3
  for f in bin/mountfs sqfs/bin/{initd,boa,inetd,polld,timed,ksid,cli,handler}; do
    file "$f"
    readelf -h "$f"
    readelf -d "$f" | grep NEEDED || :
  done
  echo "=== guest /etc/version /etc/inetd.conf and Boa settings ==="
  cat etc/version etc/inetd.conf
  grep -E '^[A-Za-z]' etc/boa.conf
} >> "$O/layout.txt" 2>&1

# 2. Start the unmodified supplied tool first. Only add VM network restriction and serial logging.
export GOPATH="$W/gopath" GOENV=off GOMAXPROCS=3
export IOT_QEMU_MIPSEB="$W/qemu-system-mips" LAB_OUT="$O"
cat > "$IOT_QEMU_MIPSEB" <<'SH'
#!/bin/bash
set -eu
args=()
while (( $# )); do
  case "$1" in
    -nic) args+=(-nic "${2/user,/user,restrict=on,}"); shift 2 ;;
    -serial)
        if [[ "$2" == unix:* ]]; then
            socket="${2#unix:}"
            args+=(-chardev "socket,id=lablog,path=${socket%%,*},server=on,wait=off,logfile=$LAB_OUT/console.harness.log" -serial chardev:lablog)
        else args+=("$1" "$2"); fi
        shift 2 ;;
    *) args+=("$1"); shift ;;
  esac
done
printf '%q ' /usr/bin/qemu-system-mips "${args[@]}" > "$LAB_OUT/harness.argv"
echo >> "$LAB_OUT/harness.argv"
echo "$$" > "$LAB_OUT/harness.pid.txt"
exec /usr/bin/qemu-system-mips "${args[@]}" 2>"$LAB_OUT/harness.stderr.log"
SH
chmod 700 "$IOT_QEMU_MIPSEB"
(
  cd ~/IotAgentQemu
  status=0
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B03-08/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || status=$?
  echo "$status" > "$O/boot.exit"
)
pgrep -a qemu-system | grep -F "$D/" > "$O/after-harness.txt" || :

test ! -s "$O/after-harness.txt"
# 3. Pack the original CPIO plus extra directories without host-side mknod. Run sequentially.
export GOPATH="$W/gopath" GOENV=off GOMAXPROCS=3 GOWORK=off GOPROXY=off GOSUMDB=off
K="$HOME/datasets/kernels/mipseb"
mkdir -p "$R/lab"
cp "$K/modules/"{mii,pcnet32}.ko "$R/lab/"
GOOS=linux GOARCH=mips GOMIPS=softfloat CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o "$R/lab/early" "$O/early.go"
{ qemu-system-mips --version; go version; sha256sum "$K/vmlinux-4.19.0-21-4kc-malta" "$R/lab/"*; file "$R/lab/"*; } > "$O/environment.txt"
( cd "$R"; find lab sqfs modsqfs -print0 | sort -z | cpio --null -o -H newc --owner=0:0 > "$W/overlay.cpio" ) 2> "$O/cpio.log"
cat "$W/inner.img" "$W/overlay.cpio" | gzip -1n > "$W/malta.cpio.gz"

python "$O/malta.py" original malta
# Diagnostic rc overlay, with the supported Boa arguments.
mkdir -p "$W/compat/etc" "$W/compat/lab"
python - "$R/etc/rc" "$W/compat/etc/rc" <<'PY'
from pathlib import Path
import sys
rc=Path(sys.argv[1]).read_text()
rc=rc.replace("\nmountfs\n","\nmount -t devpts devpts /dev/pts\nmount -t tmpfs tmpfs /mnt\nmount -t tmpfs tmpfs /mntlog\n")
rc=rc[:rc.index("# insert kernel module")]+"# Malta modules loaded by /lab/early\n"+rc[rc.index("cd /\n"):]
rc=rc.replace("\ninitd\n",'\necho "[lab] running initd"\ninitd\necho "[lab] initd status $?"\n')
rc=rc[:rc.index('if test -f "/modsqfs.img"')]+rc[rc.index('#if test -f "/bin/zon"'):]
rc+='\necho "[lab] end /etc/rc"\n'
Path(sys.argv[2]).write_text(rc)
PY
chmod 755 "$W/compat/etc/rc"
diff -u --label vendor/etc/rc --label compat/etc/rc "$R/etc/rc" "$W/compat/etc/rc" > "$O/rc.diff" || test $? -eq 1
sed -e 's/ -c \/etc -d/ -c \/etc/' -e 's/"\/etc", "-d"/"\/etc"/' "$O/early.go" > "$W/compat.go"
GOOS=linux GOARCH=mips GOMIPS=softfloat CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o "$W/compat/lab/early" "$W/compat.go"
( cd "$W/compat"; printf '%s\n' etc/rc lab/early | cpio -o -H newc --owner=0:0 > "$W/compat.cpio" ) 2>>"$O/cpio.log"
cat "$W/inner.img" "$W/overlay.cpio" "$W/compat.cpio" | gzip -1n > "$W/compat.cpio.gz"
python "$O/malta.py" compat compat

# Restore original rc and verify both the index and its normal first page.
mkdir -p "$W/stock/lab"
python - "$W/compat.go" "$W/stock.go" <<'PY'
from pathlib import Path
import sys
s=Path(sys.argv[1]).read_text()
s=s.replace('run("/bin/ps")','''run("/bin/ps")
    if stage=="factory" {
        fmt.Println("[lab] testing vendor netstat applet")
        run("/bin/busybox","netstat","-lntup")
        for _,f:=range []string{"/proc/modules","/proc/mounts","/proc/mtd","/proc/sysvipc/shm"} {
            fmt.Println("---",f);fmt.Print(read(f))
        }
    }''')
Path(sys.argv[2]).write_text(s)
PY
GOOS=linux GOARCH=mips GOMIPS=softfloat CGO_ENABLED=0 go build -trimpath -ldflags='-s -w' -o "$W/stock/lab/early" "$W/stock.go"
( cd "$W/stock"; echo lab/early | cpio -o -H newc --owner=0:0 > "$W/stock.cpio" ) 2>>"$O/cpio.log"
cat "$W/inner.img" "$W/overlay.cpio" "$W/stock.cpio" | gzip -1n > "$W/stock.cpio.gz"
python "$O/malta.py" stock stock

# 4. Capture provenance and prepare the human-readable evidence files.
{
  echo '=== CGI entry, archive version, kernel and module checks ==='
  grep 'AAZI' "$W/trailer.bin"
  file "$R/sqfs/home/web/cgi-bin/dispatcher.cgi"
  readelf -h "$R/sqfs/home/web/cgi-bin/dispatcher.cgi"
  sha256sum "$R"/{bin/busybox,etc/rc,sqfs/bin/{boa,initd},sqfs/home/web/{index.html,cgi-bin/dispatcher.cgi},sqfs.img,modsqfs.img}
  echo '=== Full outer CPIO list also in cpio.list ==='
} >> "$O/layout.txt"
cpio -itv < "$W/inner.img" > "$O/cpio.list" 2> "$O/cpio-count.log"
{
  date -Is; hostname; uname -srmo
  qemu-system-mips -machine help
  git -C ~/IotAgentQemu rev-parse HEAD || :
  sha256sum emu_boot_probe.py
  file "$K/vmlinux-4.19.0-21-4kc-malta"
  sha256sum "$W"/{inner.img,vmlinux_org.bin,malta.cpio.gz,stock.cpio.gz,compat.cpio.gz}
  readelf -h "$K/vmlinux-4.19.0-21-4kc-malta"
  curl -q --version
} >> "$O/environment.txt" 2>&1

python "$O/report.py"
# Cleanup is automatic on exit.
