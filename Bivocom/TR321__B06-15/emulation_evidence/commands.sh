#!/usr/bin/env bash
# From the client: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B06-15/out/commands.sh'
# Replays the recorded sequence in a fresh subdirectory. All paths are remote.
# To review only: cd ~/lab_runs/B06-15 && ~/.conda/envs/iotverify/bin/python -B out/verify.py
set -euo pipefail
umask 077
export PATH="$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH"
cd "$HOME/lab_runs/B06-15"
LAB=$PWD
test -f "$LAB/sample.fw"
sha256sum --check out/sample.sha256
# The original run used BASE=$LAB. Keep its artifacts intact on replay.
BASE=$(mktemp -d "$LAB/out/r.XXXXXX")
echo "Remote replay directory: $BASE"
cd "$BASE"
ln -s "$LAB/sample.fw" sample.fw
ln -s "$LAB/emu_boot_probe.py" emu_boot_probe.py
mkdir out
cp "$LAB"/out/{sample.sha256,full_boot.py,start.sh,observe.sh,observe-log.sh,verify.py} out/
OUT=$BASE/out
W=$BASE/_work
PY=$HOME/.conda/envs/iotverify/bin/python
Q=$HOME/IotAgentQemu
mkdir -p "$OUT" "$W"/{cache,tmp,config}
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" PYTHONDONTWRITEBYTECODE=1
export PYTHONNOUSERSITE=1 LC_ALL=C
export GOCACHE="$W/cache/go-build" GOPATH="$W/gopath" GOTMPDIR="$TMPDIR" GOMAXPROCS=4 GOENV=off
export GOTELEMETRY=off GOTOOLCHAIN=local GOWORK=off
ulimit -c 0
cleanup_lab() {
    cd "$BASE" || return 1
    {
        date -Is
        echo 'pgrep -a qemu-system (unrelated commands shortened to PID and executable)'
        pgrep -a qemu-system | awk -v w="$W/" 'index($0,w) {print; next} {print $1,$2,"[unrelated]"}' || :
    } >out/qemu.after
    if grep -Fq "$W/" out/qemu.after; then
        echo 'A QEMU instance still references this run. Keeping workspace.' >&2
        return 1
    fi
    test "$W" = "$PWD/_work" && test ! -L "$W" || return 1
    rm -rf -- "$W"
    test ! -e "$W" || return 1
    echo '_work removed' >>out/qemu.after
    sha256sum --check out/sample.sha256 | tee out/sample.check
}
trap cleanup_lab EXIT
pgrep -a qemu-system | awk '{print $1,$2}' >out/qemu.before || :
# Archive listing, two SquashFS filesystems and original ELF headers.
sha256sum --check out/sample.sha256
7z l sample.fw >out/layout.txt
7z x -y -o_work/zip sample.fw >out/unzip.log
for v in A B; do
    img=("$W/zip/Firmware of TR321/TR321-$v Standard Firmware/"*.img)
    mkdir -p "$W/$v" "$OUT/$v"
    { echo "=== TR321-$v ==="; sha256sum "${img[0]}"; file "${img[0]}"; od -Ax -tx1z -N 128 "${img[0]}"; binwalk "${img[0]}"; } >>out/layout.txt 2>&1
done
for v in A B; do
    img=("$W/zip/Firmware of TR321/TR321-$v Standard Firmware/"*.img)
    d="$W/$v/rootfs"
    echo "=== TR321-$v original SquashFS ===" >>out/layout.txt
    unsquashfs -o 2097152 -ll "${img[0]}" >>out/layout.txt
    rc=0
    unsquashfs -processors 4 -no-xattrs -o 2097152 -d "$d" "${img[0]}" >"out/$v/unpack.log" 2>&1 || rc=$?
    echo "unsquashfs exit=$rc" >>"out/$v/unpack.log"
    test -f "$d/bin/busybox"
done
for v in A B; do
    ( cd "$W/$v/rootfs"
      echo "=== TR321-$v ELF ==="
      cat etc/fw_model etc/fw_version etc/hw_model etc/fw_date etc/openwrt_release; echo
      for exe in sbin/init sbin/procd bin/busybox sbin/ubusd usr/sbin/uhttpd; do
          if test -f "$exe"; then file "$exe"; readelf -h "$exe"; fi
      done
    ) >>out/layout.txt
done
probe_images() {
(cd "$Q"; "$PY" "$BASE/emu_boot_probe.py" --help) >out/probe_help.txt
for v in A B; do
    d="$OUT/$v"
    if [[ $v == A ]]; then dest="$OUT"; else dest="$d"; fi
    date -Is >"$d/harness.time"
    rc=0
    ( cd "$Q"
      "$PY" "$BASE/emu_boot_probe.py" --rootfs "$W/$v/rootfs" --probe "GET /" --json "$dest/boot.json"
    ) >"$dest/boot.log" 2>&1 || rc=$?
    echo "exit=$rc" >>"$d/harness.time"
    date -Is >>"$d/harness.time"
    if [[ $v == A ]]; then
        cp "$dest/boot.log" "$d/"
        if test -f "$dest/boot.json"; then cp "$dest/boot.json" "$d/"; fi
    fi
    echo "TR321-$v harness rc=$rc"; tail -c 2000 "$dest/boot.log"
    if pgrep -a qemu-system | grep -F "$W/"; then echo 'live VM remains, stopping sequence' >&2; exit 1; fi
done
}
# Reproduce the original strict umask, then recover the real archive modes.
probe_images
for v in A B; do
    mkdir -p "out/$v/initial"
    mv "out/$v/"{boot.json,boot.log,harness.time,unpack.log} "out/$v/initial/"
    stat -c '%a %n' "$W/$v/rootfs/www"{,/index.html,/cgi-bin/luci} >"out/$v/initial/web-modes.txt"
    mv "$W/$v/rootfs" "$W/$v/private"
    img=("$W/zip/Firmware of TR321/TR321-$v Standard Firmware/"*.img)
    (umask 000; unsquashfs -processors 4 -no-xattrs -o 2097152 -d "$W/$v/rootfs" "${img[0]}") >"out/$v/unpack.log" 2>&1
    stat -c '%a %n' "$W/$v/rootfs/www"{,/index.html,/cgi-bin/luci} | tee "out/$v/web-modes.txt"
    echo 'unsquashfs exit=0' >>"out/$v/unpack.log"
done
probe_images
{
    hostname; date -Is; uname -srm; "$PY" --version; go version
    qemu-system-mipsel --version; curl --version | head -n 1
    type -p 7z binwalk unsquashfs readelf qemu-system-mipsel curl
    sha256sum emu_boot_probe.py "$Q"/experiments/mvp_guardrailed_harness/{vm_substrate.py,resource_closure.py,family_live_backend.py}
} >out/environment.txt
for v in A B; do
    sha256sum "$W/$v/"{private,rootfs}/www/index.html >"out/$v/index-comparison.sha256"
    ( cd "$W/$v/rootfs"
      for name in etc/fw_model etc/fw_version etc/hw_model etc/fw_date etc/openwrt_release etc/inittab; do echo "--- /$name"; cat "$name"; done
      echo '--- /etc/config/network (LAN only)'
      sed -n "/^config interface 'lan'/,/^$/p" etc/config/network
      echo '--- /etc/config/uhttpd'
      grep -E '^[[:space:]]*(list[[:space:]]+listen_http|option[[:space:]]+(home|cgi_prefix))' etc/config/uhttpd
      echo '--- /etc/rc.d'
      ls -l etc/rc.d/S*
      echo '--- /www'
      ls -ld www www/index.html www/cgi-bin/luci
      sha256sum www/index.html
    ) >"out/$v/startup-layout.txt"
done
# Native OpenWrt /sbin/init. First run saves logread, second reads syslogd's file.
for v in A B; do
    if pgrep -a qemu-system | grep -F "$W/"; then echo "prior lab VM still running" >&2; exit 1; fi
    "$PY" -u out/full_boot.py "$v" | tee "out/$v/full.log"
done
for v in A B; do
    if pgrep -a qemu-system | grep -F "$W/"; then echo "prior lab VM still running" >&2; exit 1; fi
    mkdir -p "out/$v/recheck"
    "$PY" -u out/full_boot.py "$v" --messages | tee "out/$v/recheck/full.log"
done
for f in boot.log boot.json console.log probes.txt netstat.txt luci.http; do cp "out/A/$f" "out/$f"; done
"$PY" out/verify.py | tee out/verification.txt
trap - EXIT
cleanup_lab
echo "Results: $OUT"
