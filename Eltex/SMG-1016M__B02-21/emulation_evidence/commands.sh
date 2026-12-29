#!/usr/bin/env bash
# On the workstation: ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B02-21/out/commands.sh'
# Sequential replay on Tsinghua. Keep the original evidence and write a new out/replay.* directory.
set -euo pipefail
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B02-21"
export B="$PWD" W="$PWD/_work" S="$PWD/out/scripts" PYTHONDONTWRITEBYTECODE=1
export R="$W/rootfs" K="$HOME/datasets/kernels/arm_virt"
export TMPDIR="$W/tmp" XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" XDG_STATE_HOME="$W/state" PY="$HOME/.conda/envs/iotverify/bin/python"
sha256sum -c out/sample.sha256
test -d out && test ! -L out
O=$(mktemp -d "$B/out/replay.XXXXXXXX")
export O
printf 'Results: %s\n' "$O"
mkdir "$W" || { echo "Existing _work, refusing to overwrite it" >&2; exit 1; }
cleanup() {
  local status=$?
  trap - EXIT
  if pgrep -a qemu-system | grep -F "$B/" > "$O/qemu.remaining"; then
    echo "B02-21 QEMU still running. Work directory retained." >&2
    exit 1
  fi
  rm -rf -- "$W"
  {
    date -Is
    sha256sum -c "$O/sample.sha256"
    echo 'pgrep -a qemu-system, filtered to this lab directory: no match'
    test ! -e "$W" && echo '_work removed'
  } > "$O/cleanup.txt"
  exit "$status"
}
trap cleanup EXIT
mkdir -p "$TMPDIR" "$XDG_CACHE_HOME" "$XDG_CONFIG_HOME" "$XDG_STATE_HOME"
# The original run read emu_boot_probe.py before extraction.
cat emu_boot_probe.py >/dev/null
sha256sum sample.fw > "$O/sample.sha256"
gzip -dc sample.fw > "$W/payload"
tar -xf "$W/payload" -C "$W" --no-same-owner --no-same-permissions ./image
(
  file sample.fw "$W/payload"
  tar -tvf "$W/payload"
  cd "$W"
  file image/*
  cat image/version image/buildinfo
  echo
  for f in image/smg*; do echo "== $f =="; od -Ax -tx1z -N 96 "$f"; done
) > "$O/layout.txt"
for part in initrd fs fs_upd; do
  gzip -dc "$W/image/smg1016m_$part" > "$W/$part"
done
file "$W"/{initrd,fs,fs_upd} >> "$O/layout.txt"
export R="$W/rootfs"
mkdir -p "$R" "$W/parts"
for part in fs fs_upd; do
  tar -tvf "$W/$part" >> "$O/layout.txt"
  tar -xf "$W/$part" -C "$W/parts" --no-same-owner --no-same-permissions
done
7z l "$W/initrd" >> "$O/layout.txt"
debugfs -R "rdump / $R" "$W/initrd" > "$O/extract.log" 2>&1
(
 cd "$W"
 echo '=== unpacked tree (paths relative to _work) ==='
 find rootfs parts -printf '%M %s %p %l\n' | LC_ALL=C sort -k 3
 for t in parts/fs/app.tar parts/fs/clish/*.tar.gz; do echo "=== $t ==="; tar -tzvf "$t"; done
 for f in rootfs/bin/busybox rootfs/sbin/init parts/fs/{webspp,libwebs.so,mgapp,msgcore,networkd,snmpd}; do
    echo "=== $f ==="
    file "$f"
    readelf -h "$f"
    readelf -A "$f"
    readelf -d "$f" | grep NEEDED || :
 done
) >> "$O/layout.txt"
if pgrep -a qemu-system | grep -F "$B/"; then echo "Existing QEMU process" >&2; exit 1; fi
rc=0
( cd ~/IotAgentQemu && "$PY" "$B/emu_boot_probe.py" --rootfs "$R" --probe "GET /" --json "$O/boot.json" ) > "$O/boot.log" 2>&1 || rc=$?
printf 'exit=%s\n' "$rc" > "$O/boot.status"
if [ ! -s "$O/boot.json" ]; then
  "$PY" - "$O" "$R" <<'PY'
import json,sys
from pathlib import Path
out=Path(sys.argv[1])
log=(out/'boot.log').read_text()
try:
    meta=json.loads(log)
    origin='copied from stdout'
except ValueError:
    meta=dict(source="commands.sh, synthesized from boot.log; probe did not write JSON",rootfs=sys.argv[2],
              outcome="ToolError",host_port=None,probes=[],error=log.strip().splitlines()[-1] if log.strip() else "empty stdout/stderr")
    origin='ToolError summary by commands.sh; no JSON from emu_boot_probe.py'
(out/'boot.json').write_text(json.dumps(meta,ensure_ascii=False,indent=2)+'\n')
with (out/'boot.status').open('a') as f: print(origin,file=f)
PY
fi
(
 cd "$W"
 echo '=== additional programs, web assets and board node ==='
 for f in parts/fs/{cfgmngr,swctrl,sysmon,pa_h323,mod_conf,rtpproxy}; do file "$f"; readelf -h "$f"; done
 for t in parts/fs/{webs,rclnt}.tar.gz; do echo "=== $t ==="; tar -ztvf "$t"; done
 debugfs -R 'stat /dev/smg1016m' initrd
 echo '=== web index from application package ==='
 tar -xzOf parts/fs/webs.tar.gz ./web/index.html | sha256sum
 echo '=== Web index in initrd ==='
 sha256sum rootfs/home/web/index.html
) >> "$O/layout.txt" 2>&1
(
 date -Is
 hostname
 uname -srm
 qemu-system-arm --version
 "$PY" -V
 sha256sum "$B/emu_boot_probe.py" "$K"/vmlinuz-6.1.0-50-armmp "$K"/modules/{virtio_mmio,virtio_net,failover,net_failover,virtio_console}.ko
 qemu-system-arm -machine help
) > "$O/platform.txt"
"$PY" - <<'PY' >> "$O/platform.txt"
from pathlib import Path
import re,zlib
data=Path("_work/image/smg1016m_kernel").read_bytes()
for m in re.finditer(b'\x1f\x8b\x08',data):
    try: kernel=zlib.decompress(data[m.start():],31)
    except zlib.error: continue
    print("gzip offset",m.start(),"expanded",len(kernel))
    for s in re.findall(rb'[ -~]{7,}',kernel):
        if re.search(rb'Feroceon|smg1016|Linux version ',s): print(s.decode())
PY
guard_vm() {
 if pgrep -a qemu-system | grep -F "$B/"; then echo "B02-21 VM already running" >&2; exit 1; fi
}
guard_vm
rc=0
(
 set -x
 timeout -k 3s 12s qemu-system-arm -M versatilepb -cpu arm926 -accel tcg -m 256 -smp 1 -display none -monitor none -no-reboot -audiodev none,id=none -nic none -serial "file:$O/console.vendor.log" -kernel "$W/image/smg1016m_kernel" -initrd "$W/image/smg1016m_initrd" -append "console=ttyAMA0,115200 root=/dev/ram0 rw ramdisk_size=98304 loglevel=8"
) > "$O/vendor.log" 2>&1 || rc=$?
printf 'exit=%s\n' "$rc" >> "$O/vendor.log"
guard_vm
rc=0
(
 set -x
 timeout -k 3s 12s qemu-system-arm -M versatilepb -cpu arm926 -accel tcg -m 256 -smp 1 -display none -monitor none -no-reboot -nodefaults -audio none -nic none -serial "file:$O/console.vendor.retry.log" -kernel "$W/image/smg1016m_kernel" -initrd "$W/image/smg1016m_initrd" -append "console=ttyAMA0,115200 root=/dev/ram0 rw ramdisk_size=98304 loglevel=8"
) > "$O/vendor.retry.log" 2>&1 || rc=$?
printf 'exit=%s\n' "$rc" >> "$O/vendor.retry.log"
guard_vm
bash "$S/build.sh" > "$O/build.log" 2>&1
if pgrep -a qemu-system | grep -F "$B/"; then exit 1; fi
"$PY" "$S/run.py" > "$O/qemu.log" 2>&1 || { cat "$O/qemu.log"; exit 1; }
cat "$O/qemu.log"
# Second ARM virt run. Retain everything from the first run and change only P13 in the system configuration.
mkdir "$O/with-switch"
for evidence in "$O"/{console.log,qemu.log,guest.log,ports.json,host-ss.txt,netstat.txt,processes.txt,probes.txt,http-*.raw,http-*.stderr,https-*.raw,https-*.stderr}; do
  if [ -f "$evidence" ]; then mv "$evidence" "$O/with-switch/"; fi
done
cp "$R/etc/inittab" "$W/inittab.orig"
sed '/^P13:.*\/usr\/bin\/smg\/swctrl$/s/^/#/' "$W/inittab.orig" > "$R/etc/inittab"
diff -u "$W/inittab.orig" "$R/etc/inittab" > "$O/inittab.diff" || test "$?" = 1
grep -q '^#P13:.*swctrl$' "$R/etc/inittab"
( cd "$R"; find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc --owner=0:0 --quiet | gzip -1 ) > "$W/boot.cpio.gz"
if pgrep -a qemu-system | grep -F "$B/"; then exit 1; fi
"$PY" "$S/steady.py" > "$O/qemu.log" 2>&1 || { cat "$O/qemu.log"; exit 1; }
cat "$O/qemu.log"
guard_vm
"$PY" "$S/report.py"
"$PY" "$S/verify.py" > "$O/verification.txt"
cat "$O/verification.txt"
