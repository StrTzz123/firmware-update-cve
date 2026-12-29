#!/usr/bin/env bash
# On Tsinghua: bash ~/lab_runs/B13-27/out/commands.sh [--verify|--prepare|--run]
# Original session: ssh -o BatchMode=yes Tsinghua
# This consolidates the individual commands. Replays use a NEW job under out/.
set -eu
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd ~/lab_runs/B13-27
BASE=$PWD
SRC=$BASE/out
PY=$HOME/.conda/envs/iotverify/bin/python
export PYTHONDONTWRITEBYTECODE=1
sha256sum -c "$SRC/sample.sha256"
mode=${1:---verify}
case "$mode" in
   --verify) exec "$PY" "$SRC/verify.py" ;;
   --prepare|--run) ;;
   *) echo 'Use --verify, --prepare or --run' >&2; exit 2 ;;
esac
exec 9< "$SRC/commands.sh"
flock -n 9 || { echo 'A replay is already running.' >&2; exit 1; }
JOB=$(mktemp -d "$BASE/out/r.XXXXXX")
O=$JOB/out
W=$JOB/_work
echo "Replaying into $O"
mkdir -m700 "$O" "$W" "$W"/{tmp,cache,config,data}
HQ=$HOME/IotAgentQemu
export TMPDIR=$W/tmp TMP=$W/tmp TEMP=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_DATA_HOME=$W/data PYTHONDONTWRITEBYTECODE=1
export LC_ALL=C
export GOCACHE=$W/go-cache GOPATH=$W/go GOENV=off GOTELEMETRY=off GOTOOLCHAIN=local GOMAXPROCS=4
export IOT_QEMU_MIPSEB=$O/qemu-log.py
ulimit -c 0
# Only stop the recorded VM if its live argv also contains this job's initramfs.
stop_owned_vm() {
    local f p
    for f in "$W"/{harness,malta}.pid; do
        [ -s "$f" ] || continue
        p=$(cat "$f")
        [[ "$p" =~ ^[0-9]+$ ]] || continue
        if [ -r "/proc/$p/cmdline" ] && grep -aqF "$W/" "/proc/$p/cmdline" &&
           [ "$(readlink "/proc/$p/exe")" = /usr/bin/qemu-system-mips ]; then
           kill -TERM "$p" 2>/dev/null || :
           for i in {1..50}; do [ -d "/proc/$p" ] || break; sleep .1; done
        fi
    done
}
cleanup() {
    cd "$BASE"
    stop_owned_vm
    pgrep -a qemu-system | grep -F "$W/" > "$O/pgrep-final.txt" || :
    if [ ! -s "$O/pgrep-final.txt" ] && [ "$W" = "$JOB/_work" ]; then
        rm -rf -- "$W"
    else
        echo 'VM still present, see pgrep-final.txt' >&2
        exit 1
    fi
    sha256sum -c "$O/sample.sha256" > "$O/check-after.txt"
}
trap cleanup EXIT
trap 'exit 130' INT HUP TERM
sha256sum sample.fw > "$O/sample.sha256"
cp "$SRC"/{restore.py,qemu-log.py,pre-init.sh,after-rcS.sh,gueststat.go,mkinitrd.py,malta.py,verify.py} "$O/"
chmod 700 "$O/qemu-log.py"
# The sample uses legacy SquashFS LZMA. Keep the failing unsquashfs diagnostic.
HOME="$W" binwalk sample.fw > "$O/binwalk.txt"
R=$W/rootfs
unsquashfs -s -o 1350690 sample.fw > "$O/superblock.txt"
unsquashfs -lln -o 1350690 sample.fw > "$O/squashfs-list.txt" 2>&1 || :
dd if=sample.fw of="$W/root.sqfs" bs=1M iflag=skip_bytes skip=1350690 status=none
7z l "$W/root.sqfs" > "$O/7z-list.txt" 2>&1 || :
7z l -slt "$W/root.sqfs" > "$W/meta" || :
rc=0
7z x -y -o"$R" "$W/root.sqfs" > "$O/extract.log" 2>&1 || rc=$?
echo "7z=$rc" > "$O/status.txt"
test -d "$R/bin"
"$PY" "$O/restore.py" > "$O/restore.log"
{
  cat "$O"/{sample.sha256,binwalk.txt,superblock.txt,restore.log}
  echo '=== Firmware version ==='
  cat "$R/etc/version"
  echo '=== 7z listing including device entries ==='
  cat "$O/7z-list.txt"
  echo '=== Extracted and restored (device placeholders removed) ==='
  cd "$R"
  find . -printf '%M %s %p %l\n' | sort -k3
  echo '=== Firmware entry points and ELF headers ==='
  for f in init bin/{init,busybox,sh,boa,flash,sysconf,systemd,firstload,startweb,image_upgrade} etc/init.d/rcS lib/ld-uClibc-0.9.30.3.so; do
    file "$f"
    if test -f "$f" && ! test -L "$f" && file -b "$f" | grep -q '^ELF'; then readelf -h "$f"; readelf -d "$f" | grep NEEDED || :; fi
  done
} > "$O/layout.txt" 2>&1
cd "$BASE"
{
"$PY" - "$W" <<'PY'
import sys,pathlib,lzma
w=pathlib.Path(sys.argv[1])
image=pathlib.Path('sample.fw').read_bytes()
dec=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
kernel=dec.decompress(image[10264:1350690],max_length=4559781)
(w/'kernel.raw').write_bytes(kernel)
print('LZMA offset=10264 output=',len(kernel),'end=',dec.eof)
assert len(kernel)==4559780
PY
file "$W/kernel.raw"
sha256sum "$W/kernel.raw"
strings -a "$W/kernel.raw" | grep -E -m5 '^Linux version |^Realtek .*RTL|^RTL819[0-9xX]' || :
K=$HOME/datasets/kernels/mipseb
file "$K"/vmlinux-* "$K"/modules/{mii,pcnet32}.ko
sha256sum "$K"/vmlinux-* "$K"/modules/{mii,pcnet32}.ko emu_boot_probe.py
date -Is
uname -srm
qemu-system-mips -version
"$PY" --version
go version
curl -V | head -1
unsquashfs -version | head -1 || :
echo '--- Firmware startup references ---'
( cd "$R"
  ls -ld init bin/{init,sh} etc/boa/boa.conf tmp
  grep -nE '^::' etc/inittab
  grep -nE 'mount -t ramfs|modules_load|flatfsd|mtdblock|^startup.sh|^firstload|^init.sh|^startweb|^p910nd|^systemd' etc/init.d/rcS
  grep -nE '^cp .*boa|^boa&' bin/startweb
  grep -nE '^(Port |DocumentRoot |DirectoryIndex )' etc/boa/boa.orig.conf
  sha256sum bin/{busybox,boa,sysconf,flash} etc/init.d/rcS web/{index.html,index.htm}
)
} > "$O/platform.txt" 2>&1

if [ "$mode" = --run ]; then
# Observer for the single harness VM. No login or state-changing HTTP requests.
(
    for i in {1..480}; do
        [ ! -f "$W/harness-finished" ] || exit 0
        if [ -s "$O/harness-console.log" ] && grep -aqF '/bin/boa)' "$O/harness-console.log"; then
            sleep 3
            break
        fi
        sleep .5
    done
if [ -s "$W/harness.pid" ] && [ -f "/proc/$(cat "$W/harness.pid")/cmdline" ] && grep -aqF "$W/" "/proc/$(cat "$W/harness.pid")/cmdline"; then
    ss -ltnp | grep -E "State|pid=$(cat "$W/harness.pid")," > "$O/harness-ss.txt" || :
    port=$(sed -En 's/.*hostfwd=tcp:127.0.0.1:([0-9]+)-[0-9.]+:80,.*/\1/p' "$O/harness-argv.txt")
    if [ -n "$port" ]; then
       rc=0
       curl -q --noproxy '*' --max-time 6 -iSv -H 'Host: 192.168.0.1' -H 'Connection: close' "http://127.0.0.1:$port/" > "$O/harness-curl.txt" 2>&1 || rc=$?
       echo "harness-curl=$rc" >> "$O/status.txt"
    fi
fi
) &
observer=$!
# Original: cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python ~/lab_runs/B13-27/emu_boot_probe.py --rootfs ~/lab_runs/B13-27/_work/rootfs --probe "GET /" --json ~/lab_runs/B13-27/out/boot.json > ~/lab_runs/B13-27/out/boot.log 2>&1
test -x "$O/qemu-log.py"
cd "$HQ"
rc=0
~/.conda/envs/iotverify/bin/python ~/lab_runs/B13-27/emu_boot_probe.py --rootfs "$R" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1 || rc=$?
echo "emu_boot_probe.py=$rc" >> "$O/status.txt"
cd "$BASE"
touch "$W/harness-finished"
wait "$observer" || :
stop_owned_vm
pgrep -a qemu-system | grep -F "$W/" > "$O/after-harness.txt" || :
test ! -s "$O/after-harness.txt"
fi

# Full BusyBox init + firmware rcS. Program builds no host devices.
CGO_ENABLED=0 GOOS=linux GOARCH=mips GOMIPS=softfloat GOPROXY=off GOSUMDB=off GO111MODULE=off go build -trimpath -ldflags="-s -w" -o "$W/gueststat" "$SRC/gueststat.go"
"$PY" "$O/mkinitrd.py" > "$O/initramfs.log" 2>&1
if [ "$mode" = --prepare ]; then
    tail -1 "$O/initramfs.log"
    diff -u <(tail -1 "$SRC/initramfs.log") <(tail -1 "$O/initramfs.log")
    echo 'initramfs size and SHA-256 verified'
    exit 0
fi
"$PY" "$O/malta.py" > "$O/malta.log" 2>&1
cat "$O/malta.log"
"$PY" "$O/verify.py" "$R" > "$O/verify.txt"
cat "$O/verify.txt"
