#!/bin/bash
# Run on Tsinghua with: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B08-04/out/commands.sh'
# Keep the original results. Each replay has a fresh output directory and its own logs.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B08-04"
export B="$PWD" W="$PWD/_work" O="$PWD/out" PYTHONDONTWRITEBYTECODE=1
export TMPDIR="$W/tmp" TMP="$W/tmp" TEMP="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_DATA_HOME="$W/data" XDG_STATE_HOME="$W/state" GOCACHE="$W/go-cache" LC_ALL=C
umask 077
ulimit -c 0
export KDIR="$HOME/datasets/kernels/mipseb"
[[ "$(pwd -P)" == "$HOME/lab_runs/B08-04" && -d out && ! -L out ]]
echo "062d5c89f2645585f1ee2af3b198e1ab980065dacd9185c2555c49cf5dd04fa8  sample.fw" | sha256sum -c -
echo "bdd2bfdd1b8ba63cc9ab66d3ac547650015564c93eb0790c300a9cfbdfe969fa  emu_boot_probe.py" | sha256sum -c -
# Refuse to reuse an existing scratch directory.
mkdir "$W"
mkdir -p "$W"/{tmp,cache,config,data,state}
R=$(mktemp -d "$B/out/replay-XXXXXXXX")
export O="$R"
echo "Logs in $R"
cp "$B/out"/{guest-init.sh,observe.sh,run_vm.py,board.sh,board-read.sh} "$R/"
# Inspect only this run's QEMU processes. Other users/jobs may run QEMU.
verify_and_cleanup() {
    local alive
    alive=$(pgrep -a qemu-system | grep -F "$B/" || :)
    {
        date -u
        echo 'pgrep -a qemu-system | grep -F "$B/"'
        if [[ -n "$alive" ]]; then printf '%s\n' "$alive"; else echo "0 matching B08-04 processes"; fi
    } >"$R/cleanup.txt"
    [[ -z "$alive" && "$W" == "$HOME/lab_runs/B08-04/_work" && ! -L "$W" ]] || return 1
    rm -rf -- "$W"
    test ! -e "$W" || return 1
    echo '_work removed' >>"$R/cleanup.txt"
    sha256sum -c "$R/sample.sha256" >>"$R/cleanup.txt"
}
sha256sum sample.fw >"$O/sample.sha256"
trap verify_and_cleanup EXIT

# 1. Firmware image (64-byte header + tar), BIX (64-byte header + LZMA),
#    embedded gzip/newc. The original archive is used inside QEMU with its device nodes.
cat emu_boot_probe.py
binwalk sample.fw >"$O/binwalk.txt" 2>&1
tail -c +65 sample.fw >_work/image.tar
tar -tvf _work/image.tar >"$O/tar.txt"
tar -xf _work/image.tar --no-same-owner -C _work
binwalk _work/image/series_vmlinux.bix >"$O/bix.txt" 2>&1
tail -c +65 _work/image/series_vmlinux.bix | xz -dc --format=lzma >_work/vmlinux.bin
binwalk _work/vmlinux.bin >"$O/kernel.txt" 2>&1
python - <<'PY'
from pathlib import Path
import zlib
s=Path('_work/vmlinux.bin').read_bytes()[4299144:]
d=zlib.decompressobj(31)
r=d.decompress(s)
assert d.eof and len(s)-len(d.unused_data)==17159850 and r[:6]==b'070701' and len(r)==73913344
Path('_work/root.cpio').write_bytes(r)
PY
cpio -itv <_work/root.cpio >"$O/cpio.txt" 2>"$O/cpio.stderr"
mkdir "$W/rootfs"
(cd "$W/rootfs"; cpio -idmu --no-absolute-filenames --no-preserve-owner 'dev' 'dev/net' '[!d]*' 'd[!e]*' 'de[!v]*' < ../root.cpio) >"$O"/unpack.log 2>&1
{
  file sample.fw; cat "$O"/sample.sha256; head -c 64 sample.fw | od -Ax -tx1z
  cat "$O"/binwalk.txt "$O"/tar.txt _work/image/supportlist.txt "$O"/bix.txt "$O"/kernel.txt
  strings -a _work/vmlinux.bin | grep '^Linux version ' || true
  file _work/root.cpio
  (cd "$W/rootfs"
    ls -ld init sbin sbin/init; cat etc/version etc/inittab
    for f in bin/busybox bin/Mercury.snos bin/uhttpd bin/ubusd bin/diag lib/ld-uClibc-0.9.33.so; do
      file "$f"; readelf -h "$f"; readelf -d "$f" | grep NEEDED || true
    done
    printf '\nRootfs on host (no device nodes)\n'
    find . -printf '%y %m %s %p %l\n' | sort
  )
  printf '\nOriginal initramfs including devices\n'; cat "$O"/cpio.txt
} >"$O"/layout.txt 2>&1
{
  echo '=== Host tools and guest platform ==='
  hostname
  qemu-system-mips --version
  qemu-system-mips -machine help
  file "$KDIR"/vmlinux* "$KDIR"/modules/{mii,pcnet32}.ko
  sha256sum "$KDIR/vmlinux-4.19.0-21-4kc-malta" "$KDIR"/modules/{mii,pcnet32}.ko emu_boot_probe.py
  echo '=== Original firmware ==='
  wc -c sample.fw _work/image.tar _work/image/series_vmlinux.bix _work/vmlinux.bin _work/root.cpio
  sha256sum _work/image/series_vmlinux.bix _work/vmlinux.bin _work/root.cpio
  cat _work/rootfs/bin/sys_ver _work/rootfs/etc/version _work/rootfs/etc/inittab
  file _work/rootfs/lib/modules/3.18.24/kernel/drivers/net/switch/rtcore/rtcore.ko
  readelf -p .modinfo _work/rootfs/lib/modules/3.18.24/kernel/drivers/net/switch/rtcore/rtcore.ko | grep -E 'vermagic|depends=' || true
  echo '=== Original etc/rc with line numbers ==='
  nl -ba _work/rootfs/etc/rc
} >"$O/platform.txt" 2>&1

# 2. Exact probe command. NoWebDaemon returns before --json, so retain stdout verbatim.
rc=0
(cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B08-04/emu_boot_probe.py --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1) || rc=$?
echo "$rc" >"$O"/boot.exit
if [ ! -e "$O"/boot.json ] && python -m json.tool "$O"/boot.log >/dev/null 2>&1; then cp "$O"/boot.log "$O"/boot.json; fi
cat "$O/boot.log"
python -c 'import json,sys; assert json.load(open(sys.argv[1]))["outcome"]=="NoWebDaemon"' "$O/boot.json"

# 3. Baseline. Add network and passive observations, then exec firmware init.
mkdir -p "$W/extra/lab"
cp "$KDIR"/modules/{mii,pcnet32}.ko "$W/extra/lab/"
cp "$O/guest-init.sh" "$W/extra/lab/init"
cp "$O/observe.sh" "$W/extra/lab/observe"
chmod 755 "$W/extra/lab/"{init,observe}
(cd "$W/extra"; find lab -print0 | sort -z | cpio --null -o --format=newc --owner=0:0 >"$W/lab.cpio") 2>"$O/pack.log"
cat "$W/root.cpio" "$W/lab.cpio" | gzip -1n >"$W/boot.cpio.gz"
python "$O/run_vm.py" >"$O/run.log" 2>&1

# 4. One model from supportlist, plus markers around Mercury.snos in the RAM-only guest.
export O="$R/board"
mkdir -p "$O" "$W/extra/etc"
cp "$R"/{board.sh,board-read.sh} "$W/extra/lab/"
mv "$W/extra/lab/board-read.sh" "$W/extra/lab/board-read"
sed '/^echo .*exec original/i /bin/sh /lab/board.sh' "$R/guest-init.sh" >"$W/extra/lab/init"
python - <<'PY'
from pathlib import Path
import zlib, struct
d=Path('_work/extra/lab')
assert Path('_work/image/supportlist.txt').read_text().split()[2]=='0x60412020'
for n,sz,env in [(1,65536,b'magic_number=0x60412020\0ethaddr=52:54:00:08:04:01\0\0'),(2,4096,b'ubi_recovery=0\0\0')]:
    body=env.ljust(sz-4,b'\x00')
    (d/f'env{n}').write_bytes(struct.pack('>I',zlib.crc32(body))+body)
rc=Path('_work/rootfs/etc/rc').read_text()
assert rc.strip().splitlines()[-1].strip()=='Mercury.snos'
Path('_work/extra/etc/rc').write_text(rc[:rc.rindex('Mercury.snos')]+"""echo '[LAB] starting Mercury.snos'
Mercury.snos
ret=$?
echo "[LAB] Mercury.snos exit=$ret"
exit "$ret"
""")
PY
chmod 755 "$W/extra/etc/rc" "$W/extra/lab/init"
diff -u "$W/rootfs/etc/rc" "$W/extra/etc/rc" >"$O/rc.diff" || test $? -eq 1
(cd "$W/extra"; find lab etc/rc -print0 | sort -z | cpio --null -o --format=newc --owner=0:0 >"$W/lab2.cpio") 2>"$O/pack.log"
cat "$W/root.cpio" "$W/lab2.cpio" | gzip -1n >"$W/boot.cpio.gz"
python "$R/run_vm.py" >"$O/run.log" 2>&1
export O="$R"

# 5. Instrumented control with identical markers but without simulated board settings.
export O="$R/control"
mkdir -p "$O"
cp "$R/guest-init.sh" "$W/extra/lab/init"
chmod 755 "$W/extra/lab/init"
(cd "$W/extra"; printf '%s\n' lab lab/init lab/observe lab/mii.ko lab/pcnet32.ko etc/rc | cpio -o --format=newc --owner=0:0 >"$W/lab3.cpio") 2>"$O/pack.log"
cpio -it < "$W/lab3.cpio" >"$O/overlay.txt" 2>>"$O/pack.log"
cat "$W/root.cpio" "$W/lab3.cpio" | gzip -1n >"$W/boot.cpio.gz"
python "$R/run_vm.py" >"$O/run.log" 2>&1
export O="$R"

# 6. Compare outcomes to this sample. The EXIT trap checks QEMU, removes _work and checks SHA-256.
python - <<'PY' | tee "$R/verification.txt"
import json, os, re
from pathlib import Path
o=Path(os.environ['O'])
assert (o/'boot.log').read_bytes()==(o/'boot.json').read_bytes()
print("tool",json.loads((o/'boot.json').read_bytes())['outcome'])
for d in [o,o/'board',o/'control']:
    meta=json.loads((d/'manual.json').read_bytes())
    print(d.name,meta['start'],meta['end'],'pid',meta['pid'],'port',meta['host_port'],'exit',meta['qemu_rc'],'matches',meta['matching_processes'])
    assert not meta['matching_processes']
    log=(d/'console.log').read_bytes()
    if d==o: assert b'NP_BOARD' in log and b'Segmentation fault' in log
    if d.name=='board': assert b'ioal_init fail' in log and b'CfaNpInit returned failure' in log
    if d.name=='control': assert b'Mercury.snos exit=139' in log
    (d/'kernel.log').write_bytes(b''.join(line for line in log.splitlines(keepends=True) if re.match(rb'^\[\s*\d+\.\d+\]',line)))
    for label in ('netstat','ifconfig','snapshots'):
        assert (d/(label+'.txt')).stat().st_size>0
    assert b':8000 ' in (d/'netstat.txt').read_bytes() and b':8088 ' in (d/'netstat.txt').read_bytes()
    assert meta['checks']
    for x in meta['checks']:
        raw=(d/('http-'+x['tag']+'.raw')).read_bytes()
        ss=(d/('host-ss-'+x['tag']+'.txt')).read_bytes()
        assert ('127.0.0.1:'+str(meta['host_port'])).encode() in ss
        assert x['bytes']==len(raw) and x['rc']==0 and x['status']=='HTTP/1.1 200 OK'
        assert b'Index of /' in raw and raw.endswith(b'0\r\n\r\n')
        assert b'> GET / HTTP/1.1' in (d/('curl-'+x['tag']+'.log')).read_bytes()
        print(x['tag'],x['status'],len(raw),'bytes, directory index, complete chunk terminator')
    assert (d/'probes.txt').read_bytes()==raw
print('All captured records checked')
PY
