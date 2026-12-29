#!/usr/bin/env bash
# Replay from the SSH server. Existing evidence stays in out/, new results go in a new subdirectory.
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B16-12/out/commands.sh'
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B16-12"
B=$PWD
O=$B/out
W=$B/_work
PY=$HOME/.conda/envs/iotverify/bin/python
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" PYTHONDONTWRITEBYTECODE=1
export GOCACHE="$W/cache/go" GOTMPDIR="$W/tmp" GOPATH="$W/go" GOTELEMETRY=off GOENV=off GOTOOLCHAIN=local
export XDG_CONFIG_HOME="$W/home/.config" XDG_DATA_HOME="$W/home/.local/share" XDG_STATE_HOME="$W/home/.local/state"
R=$W/rootfs
F=$W/sysupgrade-qtech_qwp-86
S=$O
mode=${1:---all}
case "$mode" in --all|--history|--baseline|--prepare-only) ;; *) echo 'Expected --all, --history, --baseline or --prepare-only' >&2; exit 2;; esac
O=$S/replay-$(date +%Y%m%d-%H%M%S)-$$
export B16_OUTPUT=$O
mkdir "$O"
printf 'Results: %s\n' "$O"
sha256sum -c "$S/input.sha256"
mkdir "$W"  # refuse to overwrite a pre-existing workspace or run concurrently
cleanup() {
    r=$?
    trap - EXIT
    set +e
    cd "$B"
    pgrep -a qemu-system >"$O/qemu.after.txt" || :
    if grep -Fq "$W/" "$O/qemu.after.txt"; then
        echo 'This lab still has a QEMU process; preserving its working directory.' >&2
        exit 1
    fi
    sha256sum -c "$O/input.sha256" >"$O/input.check" || r=1
    rm -rf -- "$B/_work"
    exit "$r"
}
trap cleanup EXIT
mkdir "$W"/{tmp,cache,home}
pgrep -a qemu-system >"$O/qemu.before.txt" || :
sha256sum sample.fw >"$O/input.sha256"
{ date -Is; cat "$O/input.sha256"; file sample.fw; od -Ax -tx1z -N128 sample.fw; HOME="$W/home" binwalk sample.fw; } >"$O/scan.txt" 2>&1

{ date -Is; hostname; uname -a; qemu-system-aarch64 --version; "$PY" --version
  curl -q --version; file --version; readelf --version; sha256sum emu_boot_probe.py
  "$PY" emu_boot_probe.py --help
} >"$O/tools.txt" 2>&1

# Sysupgrade tar and SquashFS. Only /dev/console requires device creation. mkinit.py restores it in the archive.

tar -tvf sample.fw >"$O/archive.txt"
tar --no-same-owner -xf sample.fw -C "$W" sysupgrade-qtech_qwp-86/{CONTROL,kernel,root}
{ cat "$O/archive.txt"; cat "$F/CONTROL"; file "$F"/{kernel,root}; unsquashfs -s "$F/root"; } >"$O/image.txt" 2>&1
status=0
(umask 022; unsquashfs -no-xattrs -processors 2 -no-progress -d "$R" "$F/root") >"$O/extract.log" 2>&1 || status=$?
echo "unsquashfs exit=$status" >> "$O/extract.log"
if (( status != 0 )); then
    [[ "$status" == 2 ]] && grep -q 'dev/console, because' "$O/extract.log" && [[ $(grep -c '^create_inode:' "$O/extract.log") == 1 ]] || exit "$status"
fi

{ cat "$O/scan.txt" "$O/image.txt" "$O/extract.log"
  cat "$R/etc/openwrt_release"
  for rel in bin/busybox sbin/init sbin/procd sbin/ubusd sbin/netifd sbin/uci usr/sbin/uhttpd sbin/rpcd usr/libexec/cgi-io lib/libc.so; do
    if [[ -f "$R/$rel" && ! -L "$R/$rel" ]]; then file "$R/$rel"; readelf -h "$R/$rel"; fi
  done
  file "$R/usr/bin/selfupgrade" "$R/usr/bin/selfupgrade2" "$R/init" "$R/www/cgi-bin/luci" "$R/sbin/sysupgrade"
  printf '\n=== SquashFS contents (including device nodes) ===\n'
  unsquashfs -lln "$F/root"
} >"$O/layout.txt" 2>&1

# The provided helper exits before --json on UnsupportedArch. Preserve its JSON stdout byte for byte.

rc=0
(cd "$HOME/IotAgentQemu" && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B16-12/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || rc=$?
echo "$rc" >"$O/boot.exit"
if [[ ! -s "$O/boot.json" ]] && "$PY" -m json.tool "$O/boot.log" >/dev/null 2>&1; then cp "$O/boot.log" "$O/boot.json"; fi

"$PY" - "$F/kernel" "$W/Image.fw" >"$O/fit.txt" <<'FIT'
from pathlib import Path
import sys, struct, lzma, hashlib, gzip
fit=Path(sys.argv[1]).read_bytes()
assert fit[:4]==bytes.fromhex('d00dfeed')
pos,strings=struct.unpack_from('>II',fit,8)
stack=[]
while True:
    tag,=struct.unpack_from('>I',fit,pos)
    pos+=4
    if tag==1:
        end=fit.index(0,pos)
        stack.append(fit[pos:end].decode())
        pos=(end+4)&~3
    elif tag==2: stack.pop()
    elif tag==3:
        n,off=struct.unpack_from('>II',fit,pos)
        pos+=8
        key=fit[strings+off:fit.index(0,strings+off)].decode()
        val=fit[pos:pos+n]
        path='/'.join(stack)
        print(path, key, hex(pos), n, val if n<=130 else 'sha256='+hashlib.sha256(val).hexdigest())
        if (path,key)==('/images/kernel-1','data'):
            raw=lzma.decompress(val,format=lzma.FORMAT_ALONE)
            assert raw[56:60]==b'ARM\x64'
            Path(sys.argv[2]).write_bytes(raw)
            print('ARM64 Image bytes',len(raw),'sha256',hashlib.sha256(raw).hexdigest())
            if b'IKCFG_ST' in raw and b'IKCFG_ED' in raw:
                conf=gzip.decompress(raw.split(b'IKCFG_ST',1)[1].split(b'IKCFG_ED',1)[0]).decode()
                for l in conf.splitlines():
                    if any(s in l for s in ['PL011','VIRTIO','ARCH_VIRT','INITRD','BLK_DEV_RAM','SERIAL_8250','DEVTMPFS']): print(l)
        pos=(pos+n+3)&~3
    elif tag==4: pass
    elif tag==9: break
    else: raise RuntimeError(tag)
FIT
file "$W/Image.fw" >>"$O/fit.txt"

if [[ "$mode" == --prepare-only ]]; then exit 0; fi

# Stock FIT kernel with unmodified guest files, no NIC.

"$PY" "$S/mkinit.py" vendor >"$O/vendor.cpio.txt"
rc=0
( cd "$W"
  export HOME="$W/home"
  set -x
  timeout --kill-after=4s 25s qemu-system-aarch64 -machine virt -cpu cortex-a53 -smp 2 -m 768 -accel tcg \
    -display none -monitor none -no-reboot -nodefaults -nic none -serial stdio -pidfile "$W/vendor.pid" \
    -kernel "$W/Image.fw" -initrd "$W/vendor.cpio.gz" \
    -append 'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 keep_bootcon rdinit=/init loglevel=8 panic=-1'
) < /dev/null >"$O/vendor.console.log" 2>"$O/vendor.stderr.log" || rc=$?
echo "$rc" >"$O/vendor.exit"

# Fetch only the alternate ARM64 kernel. The userland is from sample.fw in every attempt.

url=https://downloads.openwrt.org/releases/23.05.5/targets/armsr/armv8
name=openwrt-23.05.5-armsr-armv8-generic-kernel.bin
hash=89b6ebd23c971afa069889974ad9b4186332cdbde962312cc0e7d6599232760f
(
 cd "$W"
 echo "$url/$name"
 curl -q -fsSL --retry 2 --max-time 90 "$url/sha256sums" -o sums
 grep -F "$hash *$name" sums
 curl -q -fsSL --retry 2 --max-time 150 "$url/$name" -o Image.virt
 echo "$hash  Image.virt" | sha256sum -c -
 file Image.virt
 strings Image.virt | grep -Ei 'arm,pl011|virtio,mmio|ttyAMA|Linux version ' | head -15 || :
) >"$O/kernel.txt" 2>&1

{
  for kernel in "$W/Image.fw" "$W/Image.virt"; do
    echo "=== $kernel ==="
    sha256sum "$kernel"
    strings "$kernel" | grep -ixE 'arm,pl011|virtio,mmio|ttyAMA|ttyS|ns8250|virtio_net|Linux version .*' | sort -u || :
  done
} >"$O/kernel-drivers.txt"
{
  echo "Firmware files from SquashFS"
  (cd "$R"; sha256sum init sbin/init sbin/procd usr/sbin/uhttpd www/index.html etc/rc.local usr/lib/lua/selfupgrade2.lua)
  echo "=== /init ==="; cat "$R/init"
  echo "=== /etc/inittab ==="; cat "$R/etc/inittab"
  echo "=== /etc/rc.local ==="; cat "$R/etc/rc.local"
  echo "=== /etc/board.d/02_network ==="; grep -A2 'qtech,qwp-86' "$R/etc/board.d/02_network"
  echo "=== /usr/lib/lua/selfupgrade2.lua (input files and service initialization) ==="
  nl -ba "$R/usr/lib/lua/selfupgrade2.lua" | sed -n '142,146p;156,160p;183,187p;553,559p'
} >"$O/boot-inputs.txt"

if [[ "$mode" == --history ]]; then
    # Optional reproduction of the negative controls. Only relocate the old runner's paths.
    sed -e 's/^o = .*/o = Path(os.environ["B16_OUTPUT"])/' \
        -e 's/^w = .*/w = Path(os.environ["TMPDIR"]).parent/' \
        "$S/attempt-early/run_vm.py" >"$W/earlier.py"
    for tag in attempt-gzip attempt-early; do
        mkdir "$O/$tag"
        "$PY" "$S/mkinit.py" "$tag" >"$O/$tag/initramfs.txt"
        suffix=.cpio.gz
        if [[ "$tag" == attempt-early ]]; then
            gzip -dc "$W/$tag.cpio.gz" >"$W/$tag.cpio"
            suffix=.cpio
        fi
        "$PY" "$W/earlier.py" "$tag" "$suffix" >"$O/$tag/run.log" 2>&1
    done
fi

# Uncompressed newc, virtual board label and diagnostic observers. No firmware service launched by hand.

"$PY" "$S/mkinit.py" virt >"$O/virt.cpio.txt"
gzip -dc "$W/virt.cpio.gz" >"$W/virt.cpio"
"$PY" "$S/run_vm.py" virt .cpio >"$O/run.log" 2>&1

date -Is >"$O/vendor-raw.time"

gzip -dc "$W/vendor.cpio.gz" >"$W/vendor.cpio"
rc=0
( cd "$W"
  export HOME="$W/home"
  set -x
  timeout --kill-after=4s 32s qemu-system-aarch64 -machine virt -cpu cortex-a53 -smp 2 -m 768 -accel tcg \
    -display none -monitor none -no-reboot -nodefaults -nic none -serial stdio -pidfile "$W/vendor.pid" \
    -kernel "$W/Image.fw" -initrd "$W/vendor.cpio" \
    -append 'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 keep_bootcon rdinit=/init loglevel=8 panic=-1'
) < /dev/null >"$O/vendor-raw.console.log" 2>"$O/vendor-raw.stderr.log" || rc=$?
echo "$rc" >"$O/vendor-raw.exit"

date -Is >>"$O/vendor-raw.time"

if [[ "$mode" != --baseline ]]; then

# Separate boot with a mock factory file to isolate the reason for the upgrade daemon's startup failure.

mkdir "$O/fixture"
"$PY" "$S/mkinit.py" fixture >"$O/fixture/fixture.cpio.txt"
gzip -dc "$W/fixture.cpio.gz" >"$W/fixture.cpio"
"$PY" "$S/run_vm.py" fixture .cpio >"$O/fixture/run.log" 2>&1

fi

# Check the actual uncompressed archives, including mode bits and symlink targets.
"$PY" - "$O" "$W" >"$O/initramfs-check.txt" <<'ARCHIVE_CHECK'
from pathlib import Path
import hashlib, gzip, sys
o,w=map(Path,sys.argv[1:])
rows=sum(" squashfs-root" in l for l in (o/'layout.txt').read_text().splitlines())
print('SquashFS entries including root:',rows)
for tag in ('vendor','virt','fixture'):
    g=w/(tag+'.cpio')
    if tag=='fixture' and not g.exists(): continue
    data=g.read_bytes()
    assert gzip.decompress((w/(tag+'.cpio.gz')).read_bytes())==data
    print(tag,len(data),'bytes, sha256',hashlib.sha256(data).hexdigest())
    cursor=0
    files={}
    while data[cursor:cursor+6]==b'070701':
        h=[int(data[cursor+6+i*8:cursor+14+i*8],16) for i in range(13)]
        cursor+=110
        name=data[cursor:cursor+h[11]-1].decode()
        cursor=(cursor+h[11]+3)&~3
        content=data[cursor:cursor+h[6]]
        cursor=(cursor+h[6]+3)&~3
        if name=='TRAILER!!!': break
        assert name not in files
        files[name]=(h[1],h[2],h[3],h[9],h[10],content)
    assert name=='TRAILER!!!'
    if tag=='vendor':
        vendor=files
        assert len(files)+1==rows==3310
        assert files['dev/console'][3:5]==(5,1)
    for n,val in vendor.items(): assert files[n]==val, n
    print('Original non-root entries present and identical to the vendor CPIO:',len(vendor))
    print('Additional entries:',sorted(set(files)-set(vendor)))
ARCHIVE_CHECK

if [[ -f "$S/check.py" ]]; then "$PY" "$S/check.py" "$O" >"$O/verification.json"; fi
