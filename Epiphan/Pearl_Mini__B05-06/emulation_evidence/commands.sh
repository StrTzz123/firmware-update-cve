#!/usr/bin/env bash
# Run on Tsinghua under the account that owns the sample.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B05-06"
export R=$PWD W=$PWD/_work O=$PWD/out S=$PWD/out PYTHONDONTWRITEBYTECODE=1
export TMPDIR=$W/tmp XDG_CACHE_HOME=$W/cache XDG_CONFIG_HOME=$W/config XDG_RUNTIME_DIR=$W/run
export PYTHONNOUSERSITE=1
snapshot() {
  # Only save the PID, executable and whether the process belongs to this test.
  (pgrep -a qemu-system || :) | awk '{print $1, $2, ($0 ~ /B05-06/ ? "B05-06" : "unrelated")}'
}
prepare() {
  mkdir -p "$O" "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_RUNTIME_DIR" "$W/fw"
  date -Is > "$O/start.txt"
  sha256sum sample.fw > "$O/sample.sha256"
  snapshot > "$O/qemu.before.txt"
  tar --no-same-owner --no-same-permissions -xf sample.fw -C "$W/fw" VERSIONS grub.cfg md5sum linux rootfs.sfs bootlogo.ppm up2date.pre
  {
    cat "$O/sample.sha256"
    file sample.fw
    tar -tvf sample.fw
    cd "$W/fw"
    file linux rootfs.sfs
    cat VERSIONS grub.cfg
    md5sum -c md5sum
    unsquashfs -s rootfs.sfs
    echo '--- SquashFS listing with original permissions, sizes and paths ---'
    unsquashfs -ll -processors 2 rootfs.sfs
  } > "$O/layout.txt" 2>&1
  cd "$R"
  local rc=0
  unsquashfs -processors 4 -no-progress -d "$W/rootfs" "$W/fw/rootfs.sfs" > "$O/unpack.log" 2>&1 || rc=$?
  printf 'unsquashfs exit=%d\n' "$rc" >> "$O/unpack.log"
  test "$rc" = 0 || test "$rc" = 2
}
probe() {
  local rc=0
  (cd "$HOME/IotAgentQemu" && "$HOME/.conda/envs/iotverify/bin/python" "$R/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json") > "$O/boot.log" 2>&1 || rc=$?
  echo "$rc" > "$O/boot.exit"
  if [[ ! -s $O/boot.json ]]; then
    # The early return paths print their JSON to stdout only. Preserve those bytes.
    python -c 'import json,sys; json.load(open(sys.argv[1]))' "$O/boot.log" && cp "$O/boot.log" "$O/boot.json"
  fi
}
layout() {
  {
    echo '--- x86 kernel build and embedded initramfs ---'
    python "$S/kernel_info.py"
    cpio -it < "$W/inner.cpio"
    echo '--- init.cfg ---'
    cpio -i --to-stdout init.cfg < "$W/inner.cpio"
    echo '--- original initramfs boot/device logic (selected lines) ---'
    cpio -i --to-stdout init < "$W/inner.cpio" | grep -E 'BOOTDEV=|ROOTDEV=|boot.cfg|switch_root|upgrade_rootfs|Mounting overlay'
    echo '--- original userland and kernel ELF headers ---'
    cd "$W/rootfs"
    file sbin/init etc/rc.sysinit service/httpd/run
    for f in ../vmlinux bin/busybox usr/sbin/httpd bin/php-cgi usr/sbin/configdb usr/sbin/afud lib/modules/4.19.325/kernel/drivers/net/ethernet/intel/igb/igb.ko; do
      file "$f"
      readelf -h "$f"
    done
    cat etc/inittab etc/init/inittab_httpd
  } >> "$O/layout.txt" 2>&1
  cd "$R"
}
disk() {
  {
    qemu-system-x86_64 -version
    cp "$S"/{boot.cfg,observer.sh} "$W/fw/"
    truncate -s 320M "$W/boot.ext4"
    mkfs.ext4 -F -q -m 0 -O ^orphan_file,^metadata_csum_seed -L EPIPHAN_BOOT -d "$W/fw" "$W/boot.ext4"
    python "$S/disk.py"
    partx --show "$W/sata.raw"
  } > "$O/disk.log" 2>&1
}
vm() {
  python -u "$S/run_vm.py" "$1" > "$O/$1.log" 2>&1
}
readback() {
  python "$S/readback.py" > "$O/$1/readback.txt" 2>&1
}
publish() {
  for name in console.log probes.txt probes.trace netstat.txt state.txt initlog.txt services.txt hardware.txt; do
    cp "$O/second/$name" "$O/$name"
  done
  if [[ -s $O/second/landing.txt ]]; then
    cp "$O/second/landing.txt" "$O/landing.txt"
    cp "$O/second/landing.trace" "$O/landing.trace"
  fi
  cp "$O/second/ss-during.txt" "$O/ss.txt"
}
verify() {
  local pass
  sha256sum -c "$O/sample.sha256"
  grep -Fq 'Writing new rootfs to device /dev/sda2: OK' "$O/first/console.log"
  if grep -Fq 'Upgrade rootfs (' "$O/second/console.log"; then return 1; fi
  for pass in first second; do
    grep -Fq 'Sysinit complete' "$O/$pass/initlog.txt"
    grep -Fq 'sysinit.done present' "$O/$pass/state.txt"
    grep -Fq '10.0.2.15:80' "$O/$pass/netstat.txt"
    grep -Fq 'root partition matches: True' "$O/$pass/readback.txt"
    grep -Fq 'upgrade file removed from /dev/sda1: True' "$O/$pass/readback.txt"
    grep -Fq 'HTTP/1.1 302 Found' "$O/$pass/probes.txt"
    grep -Fq '/admin/passwords.cgi' "$O/$pass/probes.txt"
    grep -Fq 'qemu exit 0' "$O/$pass.log"
    if grep -Fq LISTEN "$O/$pass/ss-after.txt"; then return 1; fi
    echo "$pass sysinit, HTTP, installed image and QEMU exit OK"
  done
  cmp "$O/probes.txt" "$O/second/probes.txt"
  cmp "$O/console.log" "$O/second/console.log"
  cmp "$O/netstat.txt" "$O/second/netstat.txt"
  cmp "$O/landing.txt" "$O/second/landing.txt"
  grep -Fq 'HTTP/1.1 200 OK' "$O/landing.txt"
  grep -Fq '<title>Reset passwords</title>' "$O/landing.txt"
  echo 'Redirect target returned the first-run page. Raw evidence copies match'
}
cleanup() {
  snapshot > "$O/qemu.after.txt"
  if grep -q ' B05-06$' "$O/qemu.after.txt"; then
    echo "B05-06 VM still present. Preserving its disk." >&2
    return 1
  fi
  if [[ $W == "$HOME/lab_runs/B05-06/_work" && -d $W && ! -L $W ]]; then
    rm -rf -- "$W"
  fi
  test ! -e "$W"
  { date -Is; echo '_work absent, no B05-06 QEMU'; sha256sum -c "$O/sample.sha256"; } > "$O/cleanup.txt"
}
# Original run sequence on the server (steps invoked separately while observing logs)
# prepare, probe, layout, disk, vm first, readback first, vm second, readback second,
# publish, verify and cleanup. Replays use a fresh results directory.
case "${1:-run}" in
  run)
    test ! -e "$W" && test ! -L "$W" || { echo "_work already exists" >&2; exit 1; }
    export O="$S/replay-$(date +%Y%m%d-%H%M%S)-$$"
    mkdir "$O"
    echo "Output in $O"
    mkdir "$W"
    trap cleanup EXIT
    prepare
    probe
    layout
    disk
    vm first
    readback first
    vm second
    readback second
    publish
    verify | tee "$O/verification.txt"
    ;;
  verify) verify;;
  *) echo 'Usage: bash out/commands.sh [run|verify]' >&2; exit 2;;
esac
