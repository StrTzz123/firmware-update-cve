#!/usr/bin/env bash
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B15-04/out/commands.sh'
# Actual run wrote to out/. Replays get their own subdirectory to preserve evidence.
# This file embeds the build steps, the per-run guest init changes and the QEMU driver.
# Never start a second VM until the preceding process has been reaped.
set -eu -o pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B15-04
LAB=$PWD
OUT=$LAB/out/replay-$(date +%Y%m%d-%H%M%S)-$$
echo "Replay logs: $OUT"
WORK=$LAB/_work
mkdir -p "$OUT"
mkdir "$WORK" || exit 1
cleanup_work() {
  cd "$LAB"
  if [[ "$WORK" == "$HOME/lab_runs/B15-04/_work" && -d "$WORK" && ! -L "$WORK" ]]; then
    rm -rf -- "$WORK"
  fi
}
trap cleanup_work EXIT
mkdir "$WORK/tmp"
export TMPDIR=$WORK/tmp TMP=$WORK/tmp TEMP=$WORK/tmp PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME=$WORK/cache XDG_CONFIG_HOME=$WORK/config
PY=$HOME/.conda/envs/iotverify/bin/python
{ date -Is; hostname; pwd; sha256sum sample.fw; file sample.fw; 7z l sample.fw; } > "$OUT/archive.txt"
pgrep -a qemu-system > "$OUT/qemu.before.txt" || :
mkdir -p "$WORK/payload"
unzip -q sample.fw wsmeasure.jar -d "$WORK/payload"
JAR=$WORK/payload/wsmeasure.jar
unzip -Z1 "$JAR" > "$OUT/jar-entries.txt"
unzip -p "$JAR" wsmeasure.manifest > "$OUT/manifest.txt"
unzip -p "$JAR" META-INF/MANIFEST.MF > "$WORK/standard.manifest" 2> "$OUT/manifest_check.log" || :
mkdir "$WORK/headers"
unzip -q "$JAR" 'Linux/*/*.so' 'cc/sferalabs/libs/iono_pi/jni/*.so' 'com/hsyco/hsyco.class' -d "$WORK/headers"
{
  cat "$OUT/archive.txt"
  sha256sum "$JAR"
  file "$JAR" "$WORK/headers/com/hsyco/hsyco.class"
  cat "$OUT/manifest_check.log" "$OUT/manifest.txt"
  for f in "$JAR" "$WORK/headers/com/hsyco/hsyco.class" "$WORK"/headers/Linux/*/*.so "$WORK"/headers/cc/sferalabs/libs/iono_pi/jni/*.so; do
    echo "=== $f ==="
    file "$f"
    readelf -h "$f" || :
  done
  echo '=== Complete JAR inventory including directories ==='
  cat "$OUT/jar-entries.txt"
} > "$OUT/layout.txt" 2>&1
# Only the outer ZIP has an unpacked payload. There is no Linux rootfs.
(
  cd "$HOME/IotAgentQemu"
  rc=0
  "$PY" "$LAB/emu_boot_probe.py" --rootfs "$WORK/payload" --probe "GET /" --json "$OUT/boot.json" > "$OUT/boot.log" 2>&1 || rc=$?
  echo "$rc" > "$OUT/boot.exit"
  # Early UnsupportedArch only prints the JSON to stdout.
  if [[ ! -s "$OUT/boot.json" ]] && "$PY" -m json.tool < "$OUT/boot.log" > /dev/null 2>&1; then
     cp "$OUT/boot.log" "$OUT/boot.json"
  fi
)
# Isolated Debian armhf guest build. Packages are extracted only.
export GNUPGHOME=$WORK/gnupg
mkdir -m 700 -p "$GNUPGHOME"
cd "$WORK"
BASE=https://deb.debian.org/debian
fetch() { curl -q -fsSL --proto '=https' --max-time 120 --retry 2 -o "$2" "$1"; }
fetch "$BASE/dists/bookworm/InRelease" InRelease
fetch "https://ftp-master.debian.org/keys/archive-key-12.asc" archive-key.asc
gpg --batch --dearmor -o archive-key.gpg archive-key.asc
gpgv --status-fd 1 --keyring "$WORK/archive-key.gpg" InRelease > "$OUT/debian-signature.log" 2>&1 || :
grep -q 'VALIDSIG .*B8B80B5B623EAB6AD8775C45B7C5D7D6350947F8' "$OUT/debian-signature.log"
fetch "$BASE/dists/bookworm/main/binary-armhf/Packages.xz" Packages.xz
awk 'length($1)==64 && $3=="main/binary-armhf/Packages.xz"{print $1," Packages.xz"}' InRelease | sha256sum -c -
xz -dc Packages.xz > Packages
R=$WORK/guest
K=$HOME/datasets/kernels/arm_virt
mkdir -p "$R" debs
cat > packages.py <<'PY'
import sys
wanted=sys.argv[1:]
found={}
for block in open('Packages',encoding='utf8').read().split('\n\n'):
    pkg=block.split('\n',1)[0].removeprefix('Package: ')
    if pkg in wanted:
        d=dict(l.split(': ',1) for l in block.splitlines() if ': ' in l)
        found[pkg]=(d['SHA256'],d['Filename'])
for pkg in wanted:
    print(pkg,*found[pkg])
PY
"$PY" packages.py openjdk-17-jre-headless busybox-static libc6 libstdc++6 libgcc-s1 zlib1g libatomic1 libnss3 libnspr4 libsqlite3-0 libjpeg62-turbo libfreetype6 libpng16-16 libbrotli1 libfontconfig1 libexpat1 fontconfig-config fonts-dejavu-core libharfbuzz0b libgraphite2-3 libglib2.0-0 libpcre2-8-0 liblcms2-2 libasound2 > "$OUT/packages.txt"
getpkg(){
  local pkg=$1 digest=$2 src=$3
  local dest=debs/$pkg.deb
  if [[ ! -s "$dest" ]] || ! echo "$digest  $dest" | sha256sum --status -c - 2>/dev/null; then
    fetch "$BASE/$src" "$dest" || return 1
  fi
  echo "$digest  $dest" | sha256sum -c -
}
export -f getpkg fetch
export BASE
xargs -P 4 -n 3 bash -c 'set -e; getpkg "$@"' _ < "$OUT/packages.txt" > "$OUT/packages.log" 2>&1
for deb in debs/*.deb; do dpkg-deb -x "$deb" "$R"; done
mkdir -p "$R"/{dev,sys,proc,tmp,run,var/tmp,root,sbin,usr/sbin,usr/bin,mods,opt/wsmeasure}
chmod 1777 "$R"/{tmp,var/tmp}
ln -s busybox "$R/bin/sh"
cp "$K"/modules/{virtio_mmio,virtio-rng,failover,net_failover,virtio_net}.ko "$R/mods/"
cp "$JAR" "$R/opt/wsmeasure/"
printf '127.0.0.1 localhost\n10.0.2.15 b15\n::1 localhost\n' > "$R/etc/hosts"
echo 'root:x:0:0:root:/root:/bin/sh' > "$R/etc/passwd"
echo 'root:x:0:' > "$R/etc/group"
echo 'hosts: files' > "$R/etc/nsswitch.conf"
printf 'NAME=Debian\nVERSION_ID=12\nID=debian\n' > "$R/etc/os-release"
{ qemu-system-arm --version; sha256sum "$K"/vmlinuz* "$R"/mods/*.ko; file "$R/bin/busybox" "$R/usr/lib/jvm/java-17-openjdk-armhf/bin/java"; } > "$OUT/guest-build.txt"
cat > "$OUT/guest-init.sh" <<'INIT'
#!/bin/sh
export PATH=/bin:/sbin:/usr/bin:/usr/sbin:/usr/lib/jvm/java-17-openjdk-armhf/bin
export HOME=/root LANG=C TZ=UTC JAVA_HOME=/usr/lib/jvm/java-17-openjdk-armhf
/bin/busybox mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
/bin/busybox --install -s
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mkdir -p /dev/pts /dev/shm
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
hostname b15
uname -a
for mod in virtio_mmio virtio-rng failover net_failover virtio_net; do insmod /mods/$mod.ko; done
ip link set lo up
ip addr add 10.0.2.15/24 dev eth0
ip link set eth0 up
ip addr show
cd /opt/wsmeasure || poweroff -f
sha256sum wsmeasure.jar
snapshot(){
    echo "== NETSTAT BEGIN $1 =="
    cat /proc/uptime
    netstat -lntup
    echo "== NETSTAT END =="
}
snapshot baseline
echo '== java -version =='
java -version
echo '== java -jar wsmeasure.jar =='
java -Xmx256m -jar wsmeasure.jar
echo "jar_rc=$?"
echo '== java -cp wsmeasure.jar com.hsyco.hsyco =='
java -Xms32m -Xmx320m -XX:ActiveProcessorCount=2 -Djava.awt.headless=true -cp wsmeasure.jar com.hsyco.hsyco > /tmp/launch.log 2>&1 &
pid=$!
echo "java_pid=$pid"
for i in 1 2 3 4 5 6 7 8 9 10 11 12; do
    sleep 5
    snapshot "$i"
    if ! kill -0 "$pid" 2>/dev/null; then
        wait "$pid"; echo "main_rc=$?"
        break
    fi
    if [ "$i" = 2 ] || [ "$i" = 6 ]; then tail -n 15 /tmp/launch.log; fi
done
echo '== JVM OUTPUT BEGIN =='
cat /tmp/launch.log
echo '== JVM OUTPUT END =='
ls -al /opt/wsmeasure
ps
snapshot final
echo '== CURL WINDOW =='
sleep 18
snapshot after_curl
if kill -0 "$pid" 2>/dev/null; then
    echo 'Stopping Java after observation'
    kill "$pid"; sleep 2
fi
echo '== END OF OBSERVATION =='
poweroff -f
INIT
cat > "$OUT/mkinitrd.sh" <<'BUILD'
#!/bin/bash
set -eu -o pipefail
cp "$OUT/guest-init.sh" "$R/init"
chmod 755 "$R/init"
(cd "$R"; find . -print0 | LC_ALL=C sort -z | cpio --null -o --format=newc --owner=0:0) > "$WORK/guest.cpio"
ls -lh "$WORK/guest.cpio"
BUILD
export R K WORK OUT
bash "$OUT/mkinitrd.sh" >> "$OUT/guest-build.txt" 2>&1
cat > "$OUT/run_vm.py" <<'PY'
import json, os, re, shlex, signal, socket, subprocess as sp, sys, time
from pathlib import Path
from datetime import datetime, timezone
work=Path(os.environ["WORK"])
dest=Path(os.environ["OUT"])
kernel=Path(os.environ["K"])/"vmlinuz-6.1.0-50-armmp"
if len(sys.argv)>1:
    dest=dest/sys.argv[1]
    dest.mkdir(exist_ok=True)
os.environ["HOME"]=str(work)
def now(): return datetime.now(timezone.utc).isoformat()
def stop(*_): raise SystemExit(125)
for sig in (signal.SIGHUP,signal.SIGTERM): signal.signal(sig,stop)
sockets={}
for port in [80,443,8080,8443]:
    sock=socket.socket()
    sock.bind(("127.0.0.1",0))
    sockets[port]=sock
ports={g:s.getsockname()[1] for g,s in sockets.items()}
net="user,id=n0,restrict=on,ipv6=off"+''.join(f",hostfwd=tcp:127.0.0.1:{h}-10.0.2.15:{g}" for g,h in ports.items())
argv=["qemu-system-arm","-no-user-config","-M","virt","-cpu","cortex-a15","-m","1024","-smp","2","-accel","tcg",
      "-display","none","-serial","stdio","-monitor","none","-no-reboot","-kernel",str(kernel),
      "-initrd",str(work/"guest.cpio"),"-append","console=ttyAMA0 earlycon=pl011,0x9000000 rdinit=/init rootfstype=ramfs panic=1",
      "-netdev",net,"-device","virtio-net-device,netdev=n0","-device","virtio-rng-device"]
(dest/"qemu.cmd").write_text(shlex.join(argv)+"\n")
meta={"started":now(),"forwards_host_to_guest":{str(h):g for g,h in ports.items()},"curl":[]}
def save(): (dest/"vm.json").write_text(json.dumps(meta,indent=2)+"\n")
def probe():
    with (dest/"ss-host.txt").open("wb") as f:
        sp.run(["ss","-lntp","("+" or ".join(" sport = :"+str(h)+" " for h in ports.values())+")"],stdout=f,stderr=sp.STDOUT)
    with (dest/"probes.txt").open("wb") as f:
        for g,h in ports.items():
            if vm.poll() is not None: break
            scheme="https" if g in [443,8443] else "http"
            cmd=["curl","-q","--noproxy","*","--http1.1","-ivk","--raw","--connect-timeout","2","--max-time","3","-H","Host: 10.0.2.15","-H","Connection: close",f"{scheme}://127.0.0.1:{h}/"]
            f.write(f"\n--- {now()} guest={g} ---\n$ {shlex.join(cmd)}\n".encode()); f.flush()
            code=sp.run(cmd,stdout=f,stderr=sp.STDOUT).returncode
            f.write(f"\ncurl_exit={code}\n".encode())
            meta["curl"].append(dict(guest=g,host=h,exit=code))
            save()
con=dest/"console.log"
for s in sockets.values(): s.close()
with con.open("wb") as serial:
    vm=sp.Popen(argv,cwd=work,stdin=sp.DEVNULL,stdout=serial,stderr=sp.STDOUT)
    begin=time.monotonic()
    try:
        meta["pid"]=vm.pid
        save()
        while vm.poll() is None:
            raw=con.read_bytes()
            if not meta["curl"] and b"== CURL WINDOW ==" in raw:
                probe()
            if time.monotonic()-begin>185:
                meta["timeout"]=True
                break
            time.sleep(.4)
    finally:
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(6)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        meta.update(finished=now(),qemu_rc=vm.returncode,elapsed_s=round(time.monotonic()-begin,2))
        save()
        raw=con.read_bytes()
        (dest/"netstat.txt").write_bytes(b"".join(re.findall(rb"== NETSTAT BEGIN .*?== NETSTAT END ==\r*\n",raw,re.S)))
        (dest/"java.log").write_bytes(b"".join(re.findall(rb"== JVM OUTPUT BEGIN ==\r*\n(.*?)== JVM OUTPUT END ==",raw,re.S)))
        print(json.dumps(meta,indent=2))
PY
"$PY" "$OUT/run_vm.py"
(cd "$WORK/payload"; unzip -tq wsmeasure.jar) > "$OUT/jar-integrity.log" 2>&1
"$PY" packages.py net-tools > "$OUT/net-tools.txt"
read -r pkg digest src < "$OUT/net-tools.txt"
fetch "$BASE/$src" "debs/$pkg.deb"
echo "$digest  debs/$pkg.deb" | sha256sum -c - > "$OUT/net-tools.log" 
dpkg-deb -x "debs/$pkg.deb" "$R"
save_run() {
  mkdir -p "$OUT/$1"
  for item in console.log netstat.txt vm.json qemu.cmd java.log ss-host.txt probes.txt app.log; do
      if [[ -f "$OUT/$item" ]]; then mv "$OUT/$item" "$OUT/$1/"; fi
  done
  cp "$OUT"/{guest-init.sh,run_vm.py} "$OUT/$1/"
}
save_run first
sed -i 's/"-M","virt"/"-M","virt,highmem=off"/' "$OUT/run_vm.py"
"$PY" - "$OUT/guest-init.sh" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text().replace('    netstat -lntup','    /bin/netstat -lntup || busybox netstat -lntu')
s=s.replace('    sleep 5','    sleep 2').replace('10 11 12; do','10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25 26 27 28 29 30; do')
s=s.replace('snapshot final',"""echo '== APPLICATION FILES BEGIN =='
if [ -d logs ]; then
    find logs -type f | while read -r log; do
        echo "--- $log ---"
        head -c 16384 "$log"
        echo
    done
fi
echo '== APPLICATION FILES END =='
snapshot final""")
p.write_text(s)
PY
export R K WORK OUT
bash "$OUT/mkinitrd.sh" >> "$OUT/guest-build.txt" 2>&1
"$PY" "$OUT/run_vm.py"
sed -n '/^== APPLICATION FILES BEGIN ==/,/^== APPLICATION FILES END ==/p' "$OUT/console.log" > "$OUT/app.log"
"$PY" packages.py libselinux1 > "$OUT/net-libs.txt"
read -r pkg digest src < "$OUT/net-libs.txt"
fetch "$BASE/$src" "debs/$pkg.deb"
echo "$digest  debs/$pkg.deb" | sha256sum -c - > "$OUT/net-libs.log"
dpkg-deb -x "debs/$pkg.deb" "$R"
"$PY" - "$JAR" > "$OUT/inventory.txt" <<'PY'
from zipfile import ZipFile
import sys,collections
with ZipFile(sys.argv[1]) as jar:
    entries=jar.infolist()
    files=[e for e in entries if not e.is_dir()]
    print('entries',len(entries),'files',len(files),'directories',len(entries)-len(files))
    print('Java classes',sum(e.filename.endswith('.class') for e in files))
    print('www/ files',sum(e.filename.startswith('www/') for e in files))
    print('Linux root candidates', [e.filename for e in entries if e.filename in ('bin/sh','sbin/init','init','linuxrc','bin/busybox','etc/inittab','vmlinuz','zImage')])
    print('Standard manifest', [e.filename for e in entries if e.filename.upper()=='META-INF/MANIFEST.MF'])
    print('Top-level entry counts', collections.Counter(e.filename.split('/')[0] for e in entries).most_common(18))
    for e in files:
        with jar.open(e) as f: head=f.read(20)
        if head.startswith(b'\x7fELF'):
            print('ELF e_type=%d'%int.from_bytes(head[16:18],'little' if head[5]==1 else 'big'),e.filename)
        elif head.startswith((b'hsqs',b'sqsh',b'UBI#',b'070701',b'070702',b'\x27\x05\x19\x56')):
            print('Possible image', e.filename)
PY
cat "$OUT/inventory.txt" >> "$OUT/layout.txt"
save_run no-config
# Blank application config only in the disposable guest, JAR unchanged
: > "$R/opt/wsmeasure/hsyco.ini"
sed -i '/^sha256sum wsmeasure.jar/a echo "Test fixture: empty hsyco.ini"; wc -c hsyco.ini' "$OUT/guest-init.sh"
sed -i 's/^java -version$/java -Xint -version/' "$OUT/guest-init.sh"
sed -i 's/== java -version ==/== java -Xint -version ==/' "$OUT/guest-init.sh"
run_again() {
  bash "$OUT/mkinitrd.sh" >> "$OUT/guest-build.txt" 2>&1
  "$PY" "$OUT/run_vm.py"
  sed -n '/^== APPLICATION FILES BEGIN ==/,/^== APPLICATION FILES END ==/p' "$OUT/console.log" > "$OUT/app.log"
}
run_again
save_run empty-hsyco
# Additional empty file in fresh VM. No users, credentials or vendor config supplied.
: > "$R/opt/wsmeasure/access.ini"
sed -i -e '/^echo .== java -Xint -version ==/ , /^echo "jar_rc=/d' -e '/^echo "Test fixture:/a echo "Test fixture: empty access.ini"; wc -c access.ini' "$OUT/guest-init.sh"
sed -i 's/>185:/>270:/' "$OUT/run_vm.py"
run_again
save_run empty-both
# Install the same byte-for-byte application at the requested runtime filename in the guest.
mv "$R/opt/wsmeasure/wsmeasure.jar" "$R/opt/wsmeasure/hsyco.jar"
cmp "$JAR" "$R/opt/wsmeasure/hsyco.jar"
sed -i 's/wsmeasure\.jar/hsyco.jar/g' "$OUT/guest-init.sh"
"$PY" - "$OUT/guest-init.sh" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text().replace('    snapshot "$i"\n','''    snapshot "$i"
    if [ "$i" = 12 ] || [ "$i" = 24 ]; then
        tail -n 6 logs/*/*-message.log 2>/dev/null
    fi
''')
s=s.replace('snapshot after_curl','''snapshot after_curl
echo '== AFTER PROBES =='
tail -n 12 logs/*/*-message.log 2>/dev/null''')
p.write_text(s)
PY
run_again
"$PY" - "$OUT" <<'PY'
from pathlib import Path
import json,sys,re
out=Path(sys.argv[1])
runs=[]
for v in [*out.glob('*/vm.json'),out/'vm.json']:
    if v.parent != out and v.parent.name.startswith('replay-'): continue
    d=v.parent
    meta=json.loads(v.read_text())
    data=(d/'netstat.txt').read_bytes()
    console=(d/'console.log').read_bytes()
    entry={'directory':str(d.relative_to(out)),**meta,
           'serial_boot':b'Run /init as init process' in console,
           'poweroff':b'reboot: Power down' in console,
           'netstat_valid_tables':data.count(b'Active Internet connections'),
           'guest_listener_lines':sorted(set(l for l in data.decode(errors='replace').splitlines() if l.startswith(('tcp','udp')))),
           'http_status_lines': [l for l in (d/'probes.txt').read_bytes().decode('latin1').splitlines() if l.startswith('< HTTP/')]}
    runs.append(entry)
runs.sort(key=lambda r:r['started'])
(out/'runs.json').write_text(json.dumps(runs,indent=2)+'\n')
for r in runs:
    print(r['directory'],r['netstat_valid_tables'],r['guest_listener_lines'],r['http_status_lines'])
PY
cd "$LAB"
pgrep -a qemu-system > "$OUT/qemu.after.txt" || :
"$PY" - "$OUT" <<'PY' > "$OUT/check.txt"
from pathlib import Path
import sys, json
folder=Path(sys.argv[1])
live=(folder/"qemu.after.txt").read_text().splitlines()
vms=sorted(((json.loads(file.read_text()),file.parent) for file in folder.glob('**/vm.json') if not file.relative_to(folder).parts[0].startswith('replay-')),key=lambda pair: pair[0]['started'])
prev=''
for vm,d in vms:
    assert vm['started']>=prev
    prev=vm["finished"]
    serial=(d/'console.log').read_bytes()
    print(d.name,vm['pid'],vm['started'],prev,'qemu_rc',vm['qemu_rc'],'power_down',b'Power down' in serial)
    print('  guest netstat snapshots',serial.count(b'== NETSTAT BEGIN'),'curl exits',[(p['guest'],p['exit']) for p in vm["curl"]])
    assert not any(line.startswith(str(vm['pid'])+' ') and '/B15-04/_work/' in line for line in live)
assert not any('/B15-04/_work/guest.cpio' in line for line in live)
print('No overlapping task VMs. No B15-04 QEMU remaining. Other qemu-system processes:',len(live))
PY
sha256sum sample.fw > "$OUT/sample.after.sha256"
grep '  sample.fw$' "$OUT/archive.txt" | grep -E '^[0-9a-f]{64} ' | sha256sum -c - >> "$OUT/check.txt"
[[ "$WORK" == "$HOME/lab_runs/B15-04/_work" && ! -L "$WORK" ]]
rm -rf -- "$WORK"
test ! -e "$WORK" && echo '_work removed' >> "$OUT/check.txt"
date -Is >> "$OUT/check.txt"
trap - EXIT
