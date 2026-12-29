#!/usr/bin/env bash
# Run on Tsinghua using bash ~/lab_runs/B11-18/out/commands.sh
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B11-18"
BASE="$HOME/lab_runs/B11-18"
W="$BASE/_work"; O="$BASE/out"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" PYTHONDONTWRITEBYTECODE=1 XDG_CONFIG_HOME="$W/config" XDG_STATE_HOME="$W/state" XDG_DATA_HOME="$W/data"
PY="$HOME/.conda/envs/iotverify/bin/python"
umask 077
test ! -e "$W" && test ! -L "$W" || { echo "_work already exists" >&2; exit 1; }
mkdir "$W"
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_STATE_HOME" "$XDG_DATA_HOME"
date -Is > "$O/start.txt"
pgrep -a qemu-system | awk '{print $1, $2}' > "$O/qemu-before.txt" || :
sha256sum sample.fw > "$O/sample.sha256"
(cd "$HOME/IotAgentQemu" && "$PY" "$BASE/emu_boot_probe.py" --help) > "$O/probe-help.txt" 2>&1
HOME="$W" binwalk sample.fw > "$O/binwalk.txt" 2>&1
# Restore the first ZIP local header only in the scratch copy.
test "$(head -c 4 sample.fw | od -An -tx1 | tr -d ' ')" = 44480304
{ printf PK; tail -c +3 sample.fw; } > "$W/package.zip"
7z x -y "-o$W/parts" "$W/package.zip" > "$O/unpack.log" 2>&1
{
  date -Is
  cat "$O/sample.sha256"
  file sample.fw
  head -c 48 sample.fw | od -Ax -tx1z
  7z l "$W/package.zip"
  file "$W"/parts/*
  for f in "$W"/parts/*squashfs.img; do
    echo "$f"; head -c 120 "$f" | od -Ax -tx1z
  done
} > "$O/layout.txt"
for name in romfs romfs_slave web custom logo; do
  n=64
  if [[ "$name" = romfs_slave ]]; then n=128; fi
  tail -c +$((n+1)) "$W/parts/$name-x.squashfs.img" > "$W/$name.fs"
  file "$W/$name.fs" >> "$O/layout.txt"
  if [[ "$name" = logo ]]; then
    7z x -y "-o$W/$name" "$W/$name.fs" >> "$O/unpack.log" 2>&1
  else
    unsquashfs -s "$W/$name.fs" >> "$O/layout.txt"
    unsquashfs -ll "$W/$name.fs" >> "$O/layout.txt"
    rc=0
    unsquashfs -no-progress -processors 3 -d "$W/$name" "$W/$name.fs" >> "$O/unpack.log" 2>&1 || rc=$?
    echo "$name extraction rc=$rc" >> "$O/unpack.log"
    test "$rc" -eq 0 || test "$rc" -eq 2
  fi
done
(cd "$W"; find romfs romfs_slave web custom logo -printf '%y %m %s %p %l\n' | LC_ALL=C sort) >> "$O/layout.txt"
(
  cd "$W"
  7z x -y -oapp romfs/usr/bin/Challenge.7z >> "$O/unpack.log" 2>&1
  for a in romfs/usr/{bin,lib}/*.7z; do 7z l "$a"; done
  for item in romfs/init romfs/bin/busybox romfs/bin/dsh romfs/usr/sbin/7za app/Challenge romfs_slave/bin/busybox; do
    file "$item"
    readelf -h "$item"
  done
  readelf -l app/Challenge
  readelf -d app/Challenge
  for i in uImage uImage_slave; do
    tail -c +65 "parts/$i.img" > "$i.bin"
    file "$i.bin"; head -c 96 "$i.bin" | od -Ax -tx1z
  done
) >> "$O/layout.txt" 2>&1
(cd "$W/romfs"; for a in etc/inittab etc/fstab etc/profile etc/init.d/*; do echo "=== /$a ==="; cat "$a"; done) > "$O/init-scripts.txt"
rc=0
(cd "$HOME/IotAgentQemu" && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B11-18/emu_boot_probe.py --rootfs "$W/romfs" --probe "GET /" --json ~/lab_runs/B11-18/out/boot.json > ~/lab_runs/B11-18/out/boot.log 2>&1) || rc=$?
echo "$rc" > "$O/boot.rc"
# The tool prints early outcomes to stdout without writing --json.
if [[ "$rc" -ne 0 ]] && "$PY" -m json.tool < "$O/boot.log" >/dev/null; then cp "$O/boot.log" "$O/boot.json"; fi
K="$HOME/datasets/kernels/arm_virt"
{
  qemu-system-arm --version
  qemu-system-arm -machine help
  ls -l "$K"
  sha256sum "$K"/vmlinuz-* "$K"/modules/{failover,net_failover,virtio_mmio,virtio_net}.ko
  for a in "$W/romfs"/{init,bin/busybox}; do file "$a"; strings "$a" | grep -m1 'BusyBox v' || :; done
} > "$O/platform.txt"
tail -c +65 "$W/uImage.bin" > "$W/zImage"
file "$W/zImage" >> "$O/layout.txt"
R="$W/romfs"
for m in web custom logo; do cp -a "$W/$m/." "$R/mnt/$m/"; done
mkdir "$R/lab"
cp "$K"/modules/{failover,net_failover,virtio_mmio,virtio_net}.ko "$R/lab/"
cat > "$R/lab/start" <<'LABINIT'
#!/bin/sh
export PATH=/usr/local/bin:/usr/bin:/usr/sbin:/bin:/sbin
echo '[LAB] loading virtio modules'
for m in virtio_mmio failover net_failover virtio_net; do
  insmod /lab/$m.ko
  echo "[LAB] insmod $m rc=$?"
done
ifconfig lo 127.0.0.1 up
ifconfig eth0 192.168.1.101 netmask 255.255.255.0 up
ifconfig eth1 10.1.0.1 netmask 255.255.0.0 up
/lab/watch </dev/null &
echo '[LAB] exec /sbin/init'
exec /sbin/init
LABINIT
cat > "$R/lab/watch" <<'LABWATCH'
#!/bin/sh
for delay in 5 12 15 20 25 30; do
 sleep "$delay"
 echo
 echo '=== LAB SNAPSHOT ==='
 cat /proc/uptime
 ps
 ifconfig -a
 ls -l /var/Challenge /mnt/web/index.htm
 echo '=== LAB NET BEGIN ==='
 netstat -an
 cat /proc/net/tcp /proc/net/tcp6 /proc/net/udp /proc/net/udp6
 echo '=== LAB NET END ==='
done
LABWATCH
# stdin inherited from the serial console, /dev populated by kernel + rcS
sed -i 's|/lab/watch </dev/null \&|/lab/watch \&|' "$R/lab/start"
chmod 755 "$R/lab/start" "$R/lab/watch"
pack_root() {
  (cd "$W/romfs" && find . -print0 | LC_ALL=C sort -z | cpio --null -o --quiet -H newc -R 0:0 | gzip -1 > "$W/firmware.cpio.gz")
}
pack_root
ls -lh "$W/firmware.cpio.gz" >> "$O/layout.txt"
cat > "$W/vm.py" <<'PYRUN'
from pathlib import Path
import json, os, sys, socket, time, signal, shlex, subprocess as sp, re
base = Path.cwd()
w = base / '_work'
kind = sys.argv[1]
out = base / 'out' / kind
out.mkdir(exist_ok=True)
native = kind == 'vendor'
kernel = w / 'zImage' if native else Path.home() / 'datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp'
cmd = ['qemu-system-arm','-M','virt,highmem=off','-cpu','cortex-a15','-m','1024M','-smp','1','-accel','tcg',
       '-nodefaults','-display','none','-monitor','none','-serial','stdio','-no-reboot',
       '-kernel',str(kernel),'-initrd',str(w/'firmware.cpio.gz'),'-append',
       'console=ttyAMA0,115200 earlycon=pl011,0x09000000 rdinit='+('/init' if native else '/lab/start')+' loglevel=7 panic=-1 net.ifnames=0',
       '-pidfile',str(w/'vm.pid')]
ports = {}
if native:
    cmd += ['-nic','none']
else:
    socks = []
    for guest in [80,443]:
        s = socket.socket()
        s.bind(('127.0.0.1',0))
        socks.append(s)
        ports[guest]=s.getsockname()[1]
    forward = ''.join(',hostfwd=tcp:127.0.0.1:%d-192.168.1.101:%d'%(hp,gp) for gp,hp in ports.items())
    cmd += ['-netdev','user,id=l,restrict=on,net=192.168.1.0/24,host=192.168.1.1'+forward,
            '-device','virtio-net-device,netdev=l,mac=52:54:00:18:11:01',
            '-netdev','user,id=r,restrict=on,net=10.1.0.0/16,host=10.1.0.2',
            '-device','virtio-net-device,netdev=r,mac=52:54:00:18:11:02']
    for s in socks: s.close()
(out/'qemu.cmd').write_text(shlex.join(cmd)+'\n')
meta={'start':time.strftime('%FT%T%z'),'guest_to_host_ports':ports,'kind':kind}
log = out/'console.log'
def stop(sig,frame):
    raise SystemExit('received signal '+str(sig))
for sig in (signal.SIGTERM,signal.SIGHUP): signal.signal(sig,stop)
def info():
    (out/'run.json').write_text(json.dumps(meta,indent=2)+'\n')
def wait_until(sec):
    try: vm.wait(timeout=max(.01,sec-(time.monotonic()-t0)))
    except sp.TimeoutExpired: pass
with log.open('wb') as serial, (out/'qemu.stderr').open('wb') as err, (out/'probes.txt').open('wb') as probe:
    t0=time.monotonic()
    vm=sp.Popen(cmd,stdin=sp.DEVNULL,stdout=serial,stderr=err)
    try:
        meta['pid']=vm.pid
        info()
        if native:
            wait_until(14)
        else:
            for sec in [14,31,55,67]:
                wait_until(sec)
                if vm.poll() is not None: break
                with (out/'ss-host.txt').open('ab') as ss:
                    ss.write(('t=%d\n'%sec).encode()); ss.flush()
                    sp.run(['ss','-ltnp','sport = :%d or sport = :%d'%(ports[80],ports[443])],stdout=ss,stderr=ss)
                for guest,port in ports.items():
                    scheme = 'http' if guest==80 else 'https'
                    request = ['curl','-q','--noproxy','*','-kisSv','--connect-timeout','2','--max-time','4',
                               '-H','Host: 192.168.1.101',f'{scheme}://127.0.0.1:{port}/']
                    probe.write(('\n== t=%ds %s ==\n'%(sec,shlex.join(request))).encode()); probe.flush()
                    ret=sp.run(request,stdout=probe,stderr=probe,timeout=7)
                    probe.write(('\n[curl rc=%d]\n'%ret.returncode).encode()); probe.flush()
            wait_until(76)
    finally:
        meta['before_stop_rc']=vm.poll()
        if vm.poll() is None:
            vm.terminate()
            try: vm.wait(timeout=6)
            except sp.TimeoutExpired: vm.kill(); vm.wait()
        meta.update(rc=vm.returncode,elapsed_s=round(time.monotonic()-t0,3),stop=time.strftime('%FT%T%z'))
        info()
        print(meta,flush=True)
        raw = log.read_bytes()
        blocks = re.findall(b'=== LAB NET BEGIN ===.*?=== LAB NET END ===[^\n]*\n?',raw,re.S)
        (out/'netstat.txt').write_bytes(b''.join(blocks))
PYRUN
"$PY" "$W/vm.py" vendor
"$PY" "$W/vm.py" original-init
# Second armmp pass. Provide the early /dev/null that BusyBox ash needs
# for asynchronous processes, and put the LAN NIC at the lower MMIO address.
sed -i '/^\/lab\/watch/i mknod /dev/null c 1 3' "$W/romfs/lab/start"
cat > "$W/romfs/lab/watch" <<'GUESTOBS'
#!/bin/sh
for delay in 5 11 13 8 15 9; do
 sleep "$delay"
 echo
 echo '=== LAB SNAPSHOT ==='
 cat /proc/uptime
 uname -a
 ps
 ifconfig -a
 cat /sys/class/net/eth0/address /sys/class/net/eth1/address
 ls -l /var/Challenge /mnt/web/index.htm /dev/dh_resource
 echo '=== LAB NET BEGIN ==='
 cat /proc/uptime
 netstat -an
 for n in tcp tcp6 udp udp6; do echo "/proc/net/$n"; cat /proc/net/$n; done
 echo '=== LAB NET END ==='
 if [ "$delay" = 13 ]; then
  echo '=== LAB POST-INIT ==='
  cat /proc/mounts
  cat /proc/modules
  /bin/busybox --list | grep -E '^(netstat|httpd|ifconfig|dvrhelper|ps|pidof)$'
  if [ -x /var/Challenge ] && ! pidof dvrhelper && ! pidof Challenge; then
     echo '[LAB] No supervisor or application process found. Trying original /var/Challenge once.'
     (ulimit -s 6144; ulimit -c 0; /var/Challenge; echo "[LAB] direct Challenge rc=$?") &
  fi
 fi
done
GUESTOBS
"$PY" - "$W/vm.py" <<'PYORDER'
import sys,pathlib
p=pathlib.Path(sys.argv[1])
s=p.read_text()
a=s.index("    cmd += ['-netdev'")
b=s.index("            '-netdev','user,id=r",a)
c=s.index("    for s in socks:",b)
p.write_text(s[:a]+"    cmd += ["+s[b:c].strip()[:-1]+",\n            "+s[a:b].split('+= [',1)[1].strip()[:-1]+"]\n"+s[c:])
PYORDER
pack_root
"$PY" "$W/vm.py" monitored
# Preserve module and hardware details without copying the extracted binaries to out.
(
  cd "$W"
  7z x -y -omodules romfs/usr/lib/lib.7z >> "$O/unpack.log" 2>&1
  sha256sum app/Challenge romfs/bin/busybox web/index.htm
  for m in modules/lib/{driverbox,mmz,hi3536_base}.ko; do
    file "$m"; readelf -p .modinfo "$m" | grep -E 'vermagic=|depends=|name='
  done
  printf '\nGuest driver load sequence\n'
  cat romfs/usr/etc/load_modules.sh
) >> "$O/layout.txt"

# Compare the other unmodified BusyBox entry point /init with writable RAM volumes.
# Recheck service processes from /proc because the shipped pidof applet is missing.
sed -i '/^\/lab\/watch/i for p in /mnt/mtd_backup /mnt/mtd; do mount -t tmpfs tmpfs "$p"; echo "[LAB] tmpfs $p rc=$?"; done' "$W/romfs/lab/start"
sed -i 's|exec /sbin/init|exec /init|g' "$W/romfs/lab/start"
"$PY" - "$W/romfs/lab/watch" <<'PYWATCH'
import sys,pathlib
p=pathlib.Path(sys.argv[1])
s=p.read_text().replace('  if [ -x /var/Challenge ] && ! pidof dvrhelper && ! pidof Challenge; then','''  active=0
  for f in /proc/[0-9]*/comm; do
    read comm < "$f" || continue
    case "$comm" in dvrhelper|Challenge|S99rcS|rcS) active=1;; esac
  done
  echo "[LAB] /proc service or startup active=$active"
  if [ -x /var/Challenge ] && [ "$active" = 0 ] && [ -r /proc/1/comm ]; then''')
p.write_text(s)
PYWATCH
pack_root
"$PY" "$W/vm.py" ram-init
# Copy the primary run verbatim and index observations from all trials.
for f in console.log probes.txt netstat.txt ss-host.txt; do cp "$O/ram-init/$f" "$O/$f"; done
"$PY" - <<'PYSUM'
from pathlib import Path
import json, re
out=Path('out')
summary={'helper':json.loads((out/'boot.json').read_text()),'attempts':[]}
for trial in ['vendor','original-init','monitored','ram-init']:
    d=out/trial
    meta=json.loads((d/'run.json').read_text())
    log=(d/'console.log').read_bytes()
    serial=log.decode('utf-8','replace')
    nets=(d/'netstat.txt').read_text()
    curl=(d/'probes.txt').read_text()
    meta.update(console_bytes=len(log),
        rcS='[RCS]: /etc/init.d/S99rcS' in serial,
        dsh_prompt='(dsh)' in serial,
        module_errors=serial.count('invalid module format'),
        direct_rc=[int(i) for i in re.findall(r'direct Challenge rc=(\d+)',serial)],
        guest_snapshot_uptime_s=[float(i) for i in re.findall(r'^(\d+\.\d+) \d+\.\d+$',nets,re.M)],
        guest_ip_socket_rows=re.findall(r'^(?:tcp|udp)\S*\s+.*$',nets,re.M) if nets else None,
        curl_rc=[int(i) for i in re.findall(r'\[curl rc=(\d+)\]',curl)],
        http_status_lines=re.findall(r'^< HTTP/.*$',curl,re.M))
    summary['attempts'].append(meta)
    if nets:
        (d/'snapshots.txt').write_bytes(b''.join(re.findall(b'=== LAB SNAPSHOT ===.*?=== LAB NET END ===[^\n]*\n?',log,re.S)))
    if serial:
        lines=serial.splitlines()
        with (d/'milestones.txt').open('w') as f:
            for no,line in enumerate(lines,1):
                if any(x in line for x in ('[LAB]', '[RCS]', 'Linux version ', 'mtdblock8 ', 'driverbox:', 'loadmodules', 'driverbox.ko\':', 'Extracting Challenge','resource init faild', '/dev/dh_resource', 'Enter \'help\'', 'main(1, /var/', 'CMOSGetCaps','Segmentation fault', 'inet addr:', '/bin/dsh', 'LAB NET BEGIN', 'pidof:')):
                    f.write(str(no)+' '+re.sub(r'\033\[[0-9;]*m','',line)+'\n')
(out/'results.json').write_text(json.dumps(summary,indent=2)+'\n')
PYSUM
# Check the exact VM PIDs and the per-job initrd path. Leave unrelated VMs untouched.
sha256sum -c "$O/sample.sha256" | tee "$O/integrity.txt"
all_vm=$(pgrep -a qemu-system || :)
printf '%s\n' "$all_vm" | awk 'NF {print $1, $2}' > "$O/qemu-after.txt"
if [[ "$all_vm" == *"$W/firmware.cpio.gz"* ]]; then echo 'job VM still running' >&2; exit 1; fi
"$PY" - <<'PYCHECK' > "$O/cleanup.txt"
from pathlib import Path
import json
meta=json.loads(Path('out/results.json').read_text())
pids={x.split()[0] for x in Path('out/qemu-after.txt').read_text().splitlines()}
for m in meta['attempts']:
    pid=m['pid']
    if str(pid) in pids or 'stop' not in m:
        raise SystemExit('Check VM '+str(pid))
    print(m['kind'],pid,'reaped, absent from pgrep -a qemu-system')
print('No active QEMU command refers to this initramfs.')
PYCHECK
if [[ "$W" == "$HOME/lab_runs/B11-18/_work" && -d "$W" && ! -L "$W" ]]; then
  rm -rf -- "$W"
fi
test ! -e "$W"
echo '_work removed' >> "$O/cleanup.txt"
date -Is >> "$O/cleanup.txt"
