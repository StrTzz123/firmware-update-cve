#!/usr/bin/env bash
# 在 Tsinghua 上运行 bash ~/lab_runs/B07-23/out/commands.sh
# 重跑使用 out/replay-...，以保留第一次的记录。不执行刷写。
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B07-23"
LAB="$PWD"
WORK="$LAB/_work"
OUT="$LAB/out"
if [[ -f "$OUT/completed.txt" ]]; then
    OUT="$OUT/replay-$(date +%Y%m%d-%H%M%S)-$$"
fi
mkdir -p "$OUT"
mkdir -m 700 "$WORK" || { echo '_work already exists. Stop.' >&2; exit 1; }
export LAB WORK OUT
export TMPDIR="$WORK/tmp" XDG_CACHE_HOME="$WORK/cache" XDG_CONFIG_HOME="$WORK/config"
export GNUPGHOME="$WORK/gnupg" PYTHONDONTWRITEBYTECODE=1 PYTHONNOUSERSITE=1
mkdir -m 700 "$TMPDIR" "$GNUPGHOME" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME"
export DAT="$WORK/zip/0.0.0000.78.dat" ISP="$WORK/update/ISP" K="$WORK/update/ISP/Kernel"
export HAR="$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness"
PY="$HOME/.conda/envs/iotverify/bin/python"
ulimit -c 0
vm_snapshot() {
    # 只保留本任务的完整命令行，其他作业只记录 PID 与进程名。
    local output status=0
    output=$(pgrep -a qemu-system) || status=$?
    echo 'pgrep -a qemu-system'
    printf '%s\n' "$output" | awk '/B07-23-isp/{print; next} NF{print $1, $2, "(unrelated)"}'
    echo "pgrep exit=$status"
}
cleanup() {
    rc=$?
    trap - EXIT
    set +e
    cd "$LAB"
    rm -rf -- "$LAB/_work"
    {
        date -Is
        vm_snapshot
        test ! -e "$WORK" && echo '_work removed'
        sha256sum -c "$OUT/sample.sha256"
        echo "script exit=$rc"
    } >"$OUT/cleanup.log" 2>&1
    exit "$rc"
}
trap cleanup EXIT
{
    date -Is
    hostname
    uname -srmo
    qemu-system-aarch64 --version
    "$PY" -V
    vm_snapshot
} >"$OUT/environment.txt"
echo '7526852a47673d162ed5c3ad81753f07cc054c38ea2de5bf3d0bb8ad255737f6  sample.fw' >"$OUT/sample.sha256"
sha256sum -c "$OUT/sample.sha256"
(cd "$HOME/IotAgentQemu" && "$PY" "$LAB/emu_boot_probe.py" --help) >"$OUT/probe-help.txt" 2>&1
{
    date -Is
    sha256sum sample.fw emu_boot_probe.py
    file sample.fw
    unzip -l sample.fw
    unzip -o sample.fw -d _work/zip
    file _work/zip/*
    tar tvf "$DAT"
    tar --no-same-owner -xf "$DAT" -C "$WORK"
    cat "$WORK/update/product.sh" "$ISP/Bin/version.txt"
    echo
    file "$ISP"/Bin/* "$ISP"/Bin/NUC*/* "$K"/*.dat
    for f in "$ISP"/Bin/{thanos,7za,reboot,stop_watchdog}; do
        echo "=== $f ==="
        sha256sum "$f"
        readelf -h "$f"
        readelf -l "$f" | grep interpreter
        readelf -d "$f" | grep NEEDED
    done
    for f in "$K"/*.dat; do
        echo "=== $f ==="
        7z l -slt "$f"
    done
    for f in "$K"/*.size; do echo "$f"; cat "$f"; echo; done
} >"$OUT/layout.txt" 2>&1
7z l "$DAT" >"$OUT/7z.log" 2>&1
HOME="$WORK" binwalk "$DAT" >"$OUT/binwalk.log" 2>&1
# 只做普通非交互解包，未提供口令。失败产生的空文件不作镜像使用。
rc=0
7z x -o"$WORK/raw" "$K/rootfs.dat" </dev/null >"$OUT/extract-rootfs.log" 2>&1 || rc=$?
echo "7z exit=$rc" >"$OUT/extract-status.txt"
ls -l "$WORK/raw" >>"$OUT/extract-status.txt"

# 没有解开的根文件系统。把更新包中明文 Bin/ 映射到 bin/，仅做工具的架构预检。
PARTIAL="$WORK/partial-isp"
mkdir -p "$PARTIAL/bin"
cp -a "$ISP/Bin/." "$PARTIAL/bin/"
rc=0
(cd "$HOME/IotAgentQemu" && "$HOME/.conda/envs/iotverify/bin/python" "$LAB/emu_boot_probe.py" \
   --rootfs "$PARTIAL" --probe "GET /" --json "$OUT/boot.json") >"$OUT/boot.log" 2>&1 || rc=$?
{
    echo "exit=$rc"
    echo "input=$PARTIAL (only update/ISP/Bin, no original firmware rootfs)"
    if test -f "$OUT/boot.json"; then
        echo 'boot.json created by emu_boot_probe.py'
    else
        echo 'No JSON file written on early exit. Copy JSON stdout without modifying fields.'
        "$PY" -m json.tool "$OUT/boot.log" >/dev/null && cp "$OUT/boot.log" "$OUT/boot.json"
    fi
    grep '^_SUPPORTED_SUBSTRATE_ARCHES:' "$HAR/resource_closure.py"
    grep -nE 'UnsupportedArch|NoWebDaemon|if args.json:' "$LAB/emu_boot_probe.py"
} >"$OUT/boot-status.txt"

# 从清华 Ubuntu Ports 镜像下载通用 ARM64 环境，只在 _work 下解包。
VER=5.4.0-216-generic
MIRROR=https://mirrors.tuna.tsinghua.edu.cn/ubuntu-ports
export VER MIRROR
(
    cd "$WORK"
    curl -q -fsSL --retry 2 --max-time 40 "$MIRROR/dists/focal-updates/InRelease" -o InRelease
    gpgv --keyring /usr/share/keyrings/ubuntu-archive-keyring.gpg InRelease
    grep -E '^(Suite:|Date:)' InRelease
    rel=main/binary-arm64/Packages.xz
    curl -q -fsSL --retry 2 --max-time 45 "$MIRROR/dists/focal-updates/$rel" -o Packages.xz
    awk -v rel="$rel" 'length($1)==64 && $3==rel{print $1, " Packages.xz"}' InRelease | sha256sum -c -
    "$PY" - <<'PY_PACKAGES' >"$OUT/packages.sha256"
import lzma, os
ver = os.environ["VER"]
wanted = {"linux-image-"+ver,"linux-modules-"+ver,"busybox-static","libc6","libgcc-s1","libstdc++6","libssl1.1"}
for p in lzma.open("Packages.xz","rt").read().split("\n\n"):
    fields = dict(ln.split(": ",1) for ln in p.splitlines() if ln and not ln.startswith(" ") and ": " in ln)
    if fields.get("Package") in wanted and fields["Architecture"] == "arm64":
        print(fields["SHA256"], fields["Filename"], sep="  ")
        wanted.remove(fields["Package"])
if wanted: raise RuntimeError(wanted)
PY_PACKAGES
    mkdir -p base
    while read -r digest path; do
        deb=$(basename "$path")
        echo "$MIRROR/$path"
        curl -q -fsSL --retry 2 --max-time 100 "$MIRROR/$path" -o "$deb"
        echo "$digest  $deb" | sha256sum -c -
        case "$deb" in
            linux-modules-*) dpkg-deb --fsys-tarfile "$deb" | tar -tf - >modules.list ;;
            *) dpkg-deb -x "$deb" base ;;
        esac
    done <"$OUT/packages.sha256"
    file base/boot/* base/bin/busybox
    grep -E '(virtio|failover|/net/ethernet/realtek/8139cp)[^/]*\.ko' modules.list || :
) >"$OUT/packages.log" 2>&1

# 把实验内核与自建 initramfs 同原始升级包分开。升级包作为只读 virtio 块设备。
(
    cd "$WORK"
    gzip -dc "base/boot/vmlinuz-$VER" >Image
    file Image
    R="$WORK/initrd"
    mkdir -p "$R"/{bin,dev,proc,sys,tmp,run,etc,mod,usr/lib/aarch64-linux-gnu,payload}
    cp base/bin/busybox "$R/bin/"
    ln -s busybox "$R/bin/sh"
    cp -a base/lib "$R/"
    cp -a base/usr/lib/aarch64-linux-gnu/lib* "$R/usr/lib/aarch64-linux-gnu/"
    grep -E '(/config-[^/]+$|/(virtio_net|net_failover|failover|virtio_blk)\.ko$)' modules.list >selected.list
    dpkg-deb --fsys-tarfile linux-modules-"$VER"_*.deb | tar -xf - --no-same-owner -T selected.list
    grep -E '^CONFIG_(VIRTIO.*|FAILOVER|NET_FAILOVER|DEVTMPFS|BLK_DEV_INITRD)=' "boot/config-$VER"
    while read -r f; do
        case "$f" in *.ko) cp "$f" "$R/mod/"; strings "$f" | grep '^depends=' || : ;; esac
    done <selected.list
    cat >"$R/init" <<'GUEST'
#!/bin/sh
export PATH=/bin
/bin/busybox --install -s /bin
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
exec </dev/console >/dev/console 2>&1
echo '=== B07-23 generic Linux diagnostic initramfs, no vendor init ==='
uname -a
cat /proc/cmdline
for m in failover net_failover virtio_net virtio_blk; do
    insmod /mod/$m.ko
    echo "insmod $m rc=$?"
done
ip link set dev lo up
ip link set dev eth0 up
ip addr add 10.0.2.15/24 dev eth0
sleep 1
ip addr show
echo '=== Read-only firmware update TAR on /dev/vda ==='
echo "vda ro=$(cat /sys/block/vda/ro) sectors=$(cat /sys/block/vda/size)"
cd /payload
tar -xf /dev/vda
echo "tar rc=$?"
cd /payload/update/ISP || exit 2
cat Bin/version.txt
sha256sum Bin/7za Bin/thanos Bin/reboot Bin/stop_watchdog
ls -l Bin/ Kernel/
for p in Bin/7za Bin/thanos Bin/reboot Bin/stop_watchdog; do
    echo "=== loader --list $p ==="
    /lib/ld-linux-aarch64.so.1 --list "$p"
    echo "loader $p rc=$?"
done
echo '=== Inspect public archive metadata with original 7za, list only ==='
for a in Kernel/*.dat; do
    ./Bin/7za l -slt "$a" </dev/null
    echo "7za l $a rc=$?"
done
echo '=== Process snapshot ==='
ps
echo '=== NETSTAT START ==='
netstat -lntu
ns_rc=$?
echo '=== NETSTAT END ==='
echo "netstat rc=$ns_rc"
for f in tcp tcp6 udp udp6; do
    echo "--- /proc/net/$f"
    cat /proc/net/$f
done
echo '=== B07-23 READY FOR LOCAL NEGATIVE CONTROL ==='
sleep 12
echo '=== B07-23 DIAGNOSTIC END ==='
sync
poweroff -f
GUEST
    chmod 755 "$R/init"
    cd "$R"
    find . -print0 | LC_ALL=C sort -z | cpio --quiet --null -o -H newc -R 0:0 | gzip -1n >"$WORK/initrd.cpio.gz"
    cd "$WORK"
    sha256sum Image initrd.cpio.gz "$DAT"
) >"$OUT/initramfs.log" 2>&1

# 仅绑定 IPv4 loopback。无宿主目录共享，无缺省外联，绝不终止其它任务的进程。
"$PY" - <<'QEMU_RUNNER' >"$OUT/qemu-run.log" 2>&1
import json, os, shlex, signal, socket, subprocess as sp, time
from datetime import datetime
from pathlib import Path
work, out = map(lambda key: Path(os.environ[key]),("WORK","OUT"))
log = out/"console.log"
def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")
def interrupted(signum, frame):
    raise SystemExit(128+signum)
for sig in (signal.SIGHUP,signal.SIGTERM,signal.SIGINT):
    signal.signal(sig,interrupted)
for _ in range(61):
    check=sp.run(["pgrep","-a","qemu-system"],capture_output=True)
    if check.returncode == 1:
        break
    if check.returncode != 0: raise RuntimeError(check.stderr)
    print(now(),"another QEMU task is active, waiting",flush=True)
    time.sleep(3)
else:
    raise RuntimeError("QEMU busy")
with socket.socket() as s:
    s.bind(("127.0.0.1",0))
    port=s.getsockname()[1]
args=["qemu-system-aarch64","-name","B07-23-isp","-machine","virt","-cpu","cortex-a57",
      "-accel","tcg","-smp","1","-m","1024","-nodefaults","-no-user-config","-no-reboot",
      "-display","none","-monitor","none","-serial","file:"+str(log),
      "-kernel",str(work/"Image"),"-initrd",str(work/"initrd.cpio.gz"),
      "-append","console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/init loglevel=7 panic=-1",
      "-drive","file="+os.environ["DAT"]+",format=raw,if=none,readonly=on,id=update",
      "-device","virtio-blk-device,drive=update",
      "-netdev",f"user,id=lan,restrict=on,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:{port}-10.0.2.15:80",
      "-device","virtio-net-device,netdev=lan"]
print(now(),shlex.join(args),flush=True)
meta=dict(kind="generic-linux-isp-diagnostic",firmware_booted=False,
          started=now(),qemu_host_port=port,forward_to="10.0.2.15:80",guest_ready=False)
with (out/"qemu-stderr.log").open("wb") as err:
    p=sp.Popen(args,stdin=sp.DEVNULL,stdout=err,stderr=sp.STDOUT,
               cwd=work,env=dict(os.environ, HOME=str(work)),start_new_session=True)
    try:
        print(now(),"pid",p.pid,flush=True)
        meta["pid"]=p.pid
        start=time.monotonic()
        while p.poll() is None and time.monotonic()-start<120:
            buf=log.read_bytes() if log.exists() else b""
            if b"=== B07-23 READY FOR LOCAL NEGATIVE CONTROL ===" in buf:
                meta.update(guest_ready=True,ready_after_s=round(time.monotonic()-start,2))
                net=buf.split(b"=== NETSTAT START ===",1)[1].split(b"=== NETSTAT END ===",1)[0]
                (out/"netstat.txt").write_bytes(net.lstrip(b"\r\n"))
                with (out/"host-ss.txt").open("wb") as ss:
                    sp.run(["ss","-lntp","sport","=",":"+str(port)],stdout=ss,stderr=sp.STDOUT)
                if p.poll() is not None or ("pid="+str(p.pid)+",") not in (out/"host-ss.txt").read_text():
                    raise RuntimeError("host forwarding socket was not verified as this VM's")
                curl=["curl","-q","--noproxy","*","-sv","--include","--http1.1",
                      "--connect-timeout","2","--max-time","5","-H","Host: 192.168.0.1",
                      "-H","Connection: close",f"http://127.0.0.1:{port}/"]
                print(now(),shlex.join(curl),flush=True)
                with (out/"probes.txt").open("wb") as raw:
                    meta["curl_exit"]=sp.run(curl,stdout=raw,stderr=sp.STDOUT).returncode
                print(now(),"curl exit",meta["curl_exit"],flush=True)
                try: p.wait(35)
                except sp.TimeoutExpired: print("poweroff timeout")
                break
            time.sleep(.25)
    finally:
        if p.poll() is None:
            print(now(),"terminating owned QEMU after time limit or interruption")
            p.terminate()
            try: p.wait(8)
            except sp.TimeoutExpired:
                p.kill()
                p.wait()
        print(now(),"QEMU exit",p.returncode)
        buf=log.read_bytes() if log.exists() else b""
        meta.update(finished=now(),qemu_exit=p.returncode,
                    guest_finished=b"=== B07-23 DIAGNOSTIC END ===" in buf,
                    guest_poweroff=b"Power down" in buf)
        (out/"qemu.json").write_text(json.dumps(meta,indent=2)+"\n")
if not meta["guest_finished"] or p.returncode != 0:
    raise RuntimeError("diagnostic boot incomplete, see console.log and qemu-stderr.log")
QEMU_RUNNER
"$PY" - <<'VERIFY' >"$OUT/checks.txt"
import json,os,re
from pathlib import Path
out=Path(os.environ["OUT"])
def check(ok, label):
    print("OK" if ok else "FAIL",label,flush=True)
    if not ok: raise RuntimeError(label)
log=(out/"console.log").read_text()
layout=(out/"layout.txt").read_text()
meta=json.loads((out/"qemu.json").read_text())
check((out/"boot.json").read_bytes()==(out/"boot.log").read_bytes(),"probe JSON identical to stdout")
check("vda ro=1" in log and "tar rc=0" in log,"read-only update, tar extracted")
for name in ("7za","thanos","reboot","stop_watchdog"):
    digest=re.search(r"^([0-9a-f]{64})  Bin/"+name+r"$",log,re.M)
    check(digest and digest[1] in layout and "loader Bin/"+name+" rc=0" in log,name+" matches host hash, loader can resolve dependencies")
check(len(re.findall(r"^7za l Kernel/.* rc=0$",log,re.M))==7,"7 original package archive listings")
check(log.count("Method = AES-256")==7,"7 AES-256 entries")
check("netstat rc=0" in log and "Proto" in (out/"netstat.txt").read_text(),"guest netstat")
check(meta["guest_poweroff"] and meta["qemu_exit"]==0,"guest power down")
check((out/"probes.txt").is_file() and "GET / HTTP" in (out/"probes.txt").read_text(),"loopback HTTP request captured")
VERIFY
date -Is >"$OUT/completed.txt"

