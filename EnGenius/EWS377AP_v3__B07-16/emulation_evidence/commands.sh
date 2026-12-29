#!/usr/bin/env bash
# B07-16, 从本机调用示例
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B07-16/out/commands.sh'
# 首次实验在 B07-16 根目录执行下列步骤。重放时另建目录，保留原始记录。
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B07-16"
src=$PWD
mode=${1:---all}
case "$mode" in
  --all|--stock-init-only) ;;
  *) echo 'Usage: bash commands.sh [--all|--stock-init-only]' >&2; exit 2 ;;
esac
umask 077
test -f sample.fw && test -d out
sha256sum -c out/sample.sha256
replay=$(mktemp -d "$src/out/replay.XXXXXXXX")
printf 'New run: %s\n' "$replay"
cd "$replay"
ln -s "$src/sample.fw" sample.fw
mkdir out _work
unset EXTENDED
cp "$src"/out/{mkramfs.py,entry.sh,observe.sh,observe-extended.sh,observe-stock.sh,run_vm.py,summarize.py} out/
base="$PWD"
work="$base/_work"
out="$base/out"
export TMPDIR="$work/tmp" XDG_CACHE_HOME="$work/cache" XDG_CONFIG_HOME="$work/config" PYTHONPYCACHEPREFIX="$work/pycache" PYTHONDONTWRITEBYTECODE=1
export GOCACHE="$work/gocache" GOTOOLCHAIN=local
umask 077
ulimit -c 0
export GOPATH="$work/gopath" GOTMPDIR="$TMPDIR" GOENV=off GOFLAGS="-buildvcs=false" GOTELEMETRY=off
export XDG_DATA_HOME="$work/data" XDG_STATE_HOME="$work/state" HISTFILE=/dev/null

rootfs="$work/rootfs"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
finish() {
  rc=$?
  set +e
  cd "$base"
  date -Is >out/end.txt
  pgrep -a qemu-system | awk -v d="$base/" 'index($0,d)>0' >out/qemu.after.txt
  if test -s out/qemu.after.txt; then
    echo 'A VM referencing this run is still active. Keeping its files.' >&2
    exit 1
  fi
  sha256sum -c "$src/out/sample.sha256" >out/sample-check.txt || rc=1
  if [[ "$work" == "$replay/_work" && -d "$work" && ! -L "$work" ]]; then rm -rf -- "$work"; fi
  exit "$rc"
}
trap finish EXIT
{ date -Is; hostname; uname -a; } > out/start.txt
pgrep -a qemu-system | awk '{print $1,$2}' >out/qemu.before.txt || :
sha256sum sample.fw >out/sample.sha256
(cd "$HOME/IotAgentQemu"; ~/.conda/envs/iotverify/bin/python "$src/emu_boot_probe.py" --help) >out/probe-help.txt 2>&1
{
 date -Is; uname -srmo
 printf 'IotAgentQemu revision '; GIT_OPTIONAL_LOCKS=0 git -C "$HOME/IotAgentQemu" rev-parse HEAD
 printf 'Probe script and QEMU kernel checksums\n'
 sha256sum "$HOME/lab_runs/B07-16/emu_boot_probe.py" "$HOME/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp"
 for cmd in python binwalk ubireader_extract_images unsquashfs qemu-system-arm cc readelf file go; do command -v "$cmd"; done
 python --version; /usr/bin/curl --version | sed -n '1p'
 qemu-system-arm --version
 python - <<'PY'
from importlib.metadata import version
for pkg in ('ubi-reader','binwalk'):
    try: print(pkg,version(pkg))
    except Exception: pass
PY
 unsquashfs -version 2>&1 | head -1 || :
 readelf --version | sed -n '1p'
} >out/environment.txt 2>&1
# 识别外层容器，允许不支持该格式的通用工具失败。
HOME="$work" binwalk sample.fw >out/binwalk.txt 2>&1 || :
HOME="$work" binwalk -e -C "$work" sample.fw >out/binwalk-extract.txt 2>&1 || :
HOME="$work" 7z l -slt sample.fw >out/7z-list.txt 2>&1 || :
HOME="$work" unsquashfs -s sample.fw >out/unsquashfs.txt 2>&1 || :
HOME="$work" tar -tf sample.fw >out/tar-list.txt 2>&1 || :
# 使用 OpenWrt firmware-utils 的标准 Senao 容器解包功能。
set -eo pipefail
version=ee373272424c782fb2526ee94dd97a72b9c3ab38
mkdir -p "$work/fwutils"
(
cd "$work/fwutils"
for srcfile in mksenaofw.c md5.c md5.h; do
  curl -q -fsSL --retry 2 --max-time 25 "https://raw.githubusercontent.com/openwrt/firmware-utils/$version/src/$srcfile" -o "$srcfile"
done
sha256sum mksenaofw.c md5.c md5.h > "$out/fwutils.sha256"
sha256sum -c "$src/out/fwutils.sha256"
cc -std=gnu99 -O2 -o mksenaofw mksenaofw.c md5.c
)
"$work/fwutils/mksenaofw" -d sample.fw -o "$work/payload.bin" > "$out/unpack.log" 2>&1
file "$work/payload.bin" >> "$out/unpack.log"
HOME="$work" binwalk "$work/payload.bin" >out/binwalk-inner.txt 2>&1
python - <<'PY' >"$out/fit.txt"
from pathlib import Path
import struct,zlib
data=Path('_work/payload.bin').read_bytes()
def u32(i): return struct.unpack_from('>I',data,i)[0]
assert u32(0)==0xd00dfeed and len(data)==u32(4)
p,strings=u32(8),u32(12)
stack=[]; files={}
while p<len(data):
    token=u32(p);p+=4
    if token==1:
        end=data.index(b'\0',p); stack.append(data[p:end].decode());p=end+1
    elif token==2: stack.pop()
    elif token==3:
        n,idx=u32(p),strings+u32(p+4); p+=8
        key=data[idx:data.index(b'\0',idx)].decode()
        val=data[p:p+n]; node='/'.join(stack)
        if key=='data':
            name=stack[-1].split('-')[0]
            assert name in ('script','ubi','wififw_ubi_v2')
            dst=Path('_work')/(name+'.bin')
            dst.write_bytes(val);files[node]=val
            print(node,key,p,n,dst)
        elif key=='value' and len(val)==4:
            crc=zlib.crc32(files['/'.join(stack[:-1])])
            print(node,key,val.hex(),'crc32 matches:',crc==int.from_bytes(val,'big'))
            assert crc==int.from_bytes(val,'big')
        else: print(node,key,repr(val[:120]))
        p+=n
    elif token==9:break
    elif token!=4:raise ValueError(token)
    p=(p+3)&~3
PY
for name in ubi wififw_ubi_v2; do
  ubireader_display_info "$work/$name.bin" >"$out/$name.txt" 2>&1
  ubireader_extract_images -o "$work/volumes" "$work/$name.bin" >> "$out/unpack.log" 2>&1
done
find _work/volumes -type f -exec file {} + >> "$out/unpack.log"
rootfs="$work/rootfs"
unsquashfs -processors 4 -no-progress -d "$rootfs" "$work"/volumes/ubi.bin/*_vol-ubi_rootfs.ubifs >>"$out/unpack.log" 2>&1 || { rc=$?; test "$rc" -eq 2 && grep -q 'dev/console' "$out/unpack.log" || exit "$rc"; }
unsquashfs -processors 4 -no-progress -d "$work/wifi_fw" "$work"/volumes/wififw_ubi_v2.bin/*_vol-wifi_fw.ubifs >>"$out/unpack.log" 2>&1
{
  sha256sum sample.fw; file -L sample.fw
  stat -c 'size=%s bytes' sample.fw
  head -c 146 sample.fw | od -Ax -tx1z
  echo "=== FIT images ==="; cat out/fit.txt
  cat out/unpack.log
  echo "=== Main programs ==="
  (cd "$rootfs"; for f in init sbin/init sbin/procd sbin/ubusd bin/busybox usr/sbin/lighttpd usr/sbin/senao-openapi-server www/cgi-bin/api.fcgi www/cgi-bin/luci; do
    file "$f"; if [ "$(head -c4 "$f" | od -An -tx1 | tr -d ' ')" = "7f454c46" ]; then readelf -h "$f"; fi; done)
  echo '=== Original SquashFS list including device nodes ==='
  unsquashfs -lln "$work"/volumes/ubi.bin/*_vol-ubi_rootfs.ubifs
  echo '=== wifi firmware ==='
  unsquashfs -lln "$work"/volumes/wififw_ubi_v2.bin/*_vol-wifi_fw.ubifs
  echo '=== Extracted paths (size, mode, symlink target) ==='
  (cd "$work"; find rootfs wifi_fw -printf '%M %s %p %l\n' | LC_ALL=C sort -k3)
} >out/layout.txt 2>&1
(
  cd "$rootfs"
  echo '=== init ==='; cat init
  echo '=== inittab ==='; cat etc/inittab
  echo '=== service order ==='; ls -l etc/rc.d/S*
  echo '=== Web service init ==='; cat etc/init.d/lighttpd
  echo '=== HTTP(S) defaults ==='; cat etc/config/lighttpd
  echo '=== lighttpd default settings, selected lines ==='
  grep -E '^([[:blank:]]*server\.(pid-file|document-root|bind)|cgi.assign|index-file.names|\$SERVER\["socket"\]|[[:blank:]]*url.redirect)' etc/lighttpd/lighttpd.conf
  echo '=== root index ==='; cat www/index.html
  echo '=== index.caller ==='; cat www/cgi-bin/luci; echo
  echo '=== AP network defaults, selected lines ==='
  grep -E '^(config|[[:space:]]+option.*(ifname|ipaddr|proto|type|netmask))' etc/config/network
) >"$out/init-web.txt"
if [[ "$mode" == --all ]]; then
# 原始命令的 --rootfs 为 $HOME/lab_runs/B07-16/_work/rootfs，--json 和标准输出在其同级 out 内。
(
  cd "$HOME/IotAgentQemu" || exit 1
  date -Is > "$out/boot.time"
  rc=0
  ~/.conda/envs/iotverify/bin/python ~/lab_runs/B07-16/emu_boot_probe.py --rootfs "$rootfs" --probe "GET /" --json "$out/boot.json" > "$out/boot.log" 2>&1 || rc=$?
  echo "$rc" >"$out/boot.exit"
  date -Is >> "$out/boot.time"
  pgrep -a qemu-system | awk -v d="$base/" 'index($0,d)>0' >"$out/qemu.after-probe.txt" || :
  test ! -s "$out/qemu.after-probe.txt" || exit 1
)
fi
# 读取原始 FIT 内核，保留原始地址，以未压缩的 initramfs 在 virt 上试启动。
python - <<'PY' >"$out/kernel-fit.txt"
from pathlib import Path
import struct,gzip,lzma
d = next(Path('_work/volumes/ubi.bin').glob('*_vol-kernel.ubifs')).read_bytes()
def u(i):return struct.unpack_from('>I',d,i)[0]
assert u(0)==0xd00dfeed
p=u(8); s=u(12); nodes=[];fields={}
while p<u(4):
    tok=u(p); p+=4
    if tok==1:
        end=d.index(b'\0',p);nodes.append(d[p:end].decode());p=end+1
    elif tok==2:nodes.pop()
    elif tok==3:
        n=u(p); off=s+u(p+4); p+=8
        k=d[off:d.index(b'\0',off)].decode()
        node='/'.join(nodes); v=d[p:p+n]
        fields.setdefault(node,{})[k]=v
        if k=='data':print(node,k,p,n,v[:16].hex())
        else:print(node,k,repr(v[:110]))
        p+=n
    elif tok==9:break
    elif tok!=4:raise ValueError(tok)
    p=(p+3)&~3
kernel=fields['/images/kernel@1']
raw=kernel['data']
algo=kernel.get('compression',b'none').strip(b'\0')
if algo==b'gzip':raw=gzip.decompress(raw)
elif algo==b'lzma':raw=lzma.decompress(raw)
elif algo!=b'none':print('Unknown compression',algo)
Path('_work/vendor-kernel').write_bytes(raw)
PY
file _work/vendor-kernel >>out/kernel-fit.txt
if [[ "$mode" == --all ]]; then
python out/mkramfs.py >out/mkramfs.log 2>&1
gzip -dc "$work/boot.cpio.gz" >"$work/boot.cpio"
qemu-system-arm -machine help >"$out/machines.txt"
qemu-system-arm -version >"$out/qemu-version.txt"
rc=0
timeout -k 5s 18s qemu-system-arm -name B07-16-stock -M virt,highmem=off -cpu cortex-a15 -accel tcg -m 768 -smp 1 \
  -monitor none -display none -no-reboot -nic none -pidfile "$work/stock.pid" \
  -kernel "$work/vendor.uImage" -initrd "$work/boot.cpio" \
  -append 'earlycon=pl011,0x09000000 console=ttyAMA0,115200 rdinit=/init rootfstype=ramfs loglevel=8 panic=-1' \
  -serial "file:$out/vendor-console.log" >"$out/vendor-qemu.log" 2>&1 || rc=$?
echo "$rc" >"$out/vendor.exit"
pgrep -a qemu-system | awk -v d="$base/" 'index($0,d)>0' >"$out/qemu.after-stock.txt" || :
test ! -s "$out/qemu.after-stock.txt" || exit 1
# QEMU 适配内核，原厂 /init。run_vm.py 记录真实参数、逐轮 curl 和退出状态。
mkdir -p "$out/full"
python -u out/run_vm.py full >out/full/run.log 2>&1
cat out/full/run.log; tail -5 out/full/qemu.log; tail -20 out/full/console.log
# 延长观察期并采集晚期服务，等待第一台虚拟机退出后才执行。
pgrep -a qemu-system | awk -v d="$base/" 'index($0,d)>0' >"$out/qemu.after-full.txt" || :
test ! -s "$out/qemu.after-full.txt" || exit 1
EXTENDED=1 python out/mkramfs.py >out/mkramfs-extended.log 2>&1
mkdir -p out/extended
python -u out/run_vm.py extended >out/extended/run.log 2>&1
cat out/extended/run.log; tail -5 out/extended/qemu.log; tail -18 out/extended/console.log

fi
# 最终验证，保留全部原厂启动步骤，无手动启动 Web 的分支。
pgrep -a qemu-system | awk -v d="$base/" 'index($0,d)>0' >"$out/qemu.after-extended.txt" || :
test ! -s "$out/qemu.after-extended.txt" || exit 1
EXTENDED=2 python out/mkramfs.py >out/mkramfs-stock.log 2>&1
# 核实最终 newc 中固件树内的原文件和软链接，另列增补的节点。
python - <<'PY' >out/ramfs-check.txt
from pathlib import Path
import gzip,hashlib,os,stat
root=Path('_work/rootfs')
remaining=set()
for top,dirs,files in os.walk(root,followlinks=False):
    for item in dirs+files:remaining.add((Path(top)/item).relative_to(root).as_posix())
counts={'regular':0,'directory':0,'symlink':0}
extra=[]
with gzip.open('_work/boot.cpio.gz','rb') as fp:
    while True:
        h=fp.read(110)
        assert len(h)==110 and h[:6]==b'070701'
        fields=[int(h[i:i+8],16) for i in range(6,110,8)]
        mode,n,size=fields[1],fields[11],fields[6]
        name=os.fsdecode(fp.read(n)[:-1])
        fp.read(-(110+n)%4)
        b=fp.read(size)
        fp.read(-size%4)
        if name=='TRAILER!!!':break
        if name not in remaining:
            extra.append(name)
            continue
        remaining.remove(name)
        orig=root/name
        assert stat.S_IFMT(mode)==stat.S_IFMT(orig.lstat().st_mode),name
        if stat.S_ISREG(mode):
            assert b==orig.read_bytes(),name
            counts['regular']+=1
            if name in ('init','sbin/init','sbin/procd','etc/init.d/network','etc/init.d/lighttpd','usr/sbin/lighttpd','www/index.html','www/cgi-bin/luci'):
                print('byte match',hashlib.sha256(b).hexdigest(),name)
        elif stat.S_ISLNK(mode):
            assert os.fsencode(os.readlink(orig))==b,name
            counts['symlink']+=1
        elif stat.S_ISDIR(mode):counts['directory']+=1
        else: raise ValueError(name)
assert not remaining,sorted(remaining)[:10]
print('All extracted paths present. Matched counts:', counts)
print('Added rom/etc copy entries:',sum(n=='rom/etc' or n.startswith('rom/etc/') for n in extra))
print('Other added entries:',[n for n in extra if n!='rom/etc' and not n.startswith('rom/etc/')])
PY
mkdir -p out/stock-init
python -u out/run_vm.py stock-init >out/stock-init/run.log 2>&1
cat out/stock-init/run.log; tail -4 out/stock-init/qemu.log

python out/summarize.py
cat out/requests.tsv
