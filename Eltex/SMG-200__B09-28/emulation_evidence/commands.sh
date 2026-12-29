#!/usr/bin/env bash
# Run on Tsinghua. From a client:
# ssh -o BatchMode=yes Tsinghua 'bash ~/lab_runs/B09-28/out/commands.sh'
# Reproduce in a fresh output folder to preserve the first run.
set -eu
umask 077
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
cd "$HOME/lab_runs/B09-28"
export BASE="$PWD" W="$PWD/_work" O
O=$(mktemp -d "$BASE/out/replay-XXXXXXXX")
echo "Logs will go to $O"
cp "$BASE"/out/{guest-init*.sh,make_disk.py,run_vm*.py} "$O/"
# The guest-init files belong in the guest image only. Never run them on the server.
mkdir "$W" # fail safely if the working directory already exists
export TMPDIR="$W" PYTHONDONTWRITEBYTECODE=1 XDG_CACHE_HOME="$W/cache" XDG_CONFIG_HOME="$W/config" LC_ALL=C
check_vm() {
  pgrep -a qemu-system | grep -F -e 'B09-28-' -e "$BASE/" || :
}
cleanup() {
  check_vm > "$O/qemu-after.txt"
  if [ ! -s "$O/qemu-after.txt" ] && [ "$W" = "$HOME/lab_runs/B09-28/_work" ]; then
    rm -rf -- "$W"
  else
    echo "Check processes in $O/qemu-after.txt, retained $W" >&2
  fi
  sha256sum -c "$O/sample.sha256"
}
sha256sum sample.fw > "$O/sample.sha256"
trap cleanup EXIT
check_vm > "$O/qemu-before.txt"
test ! -s "$O/qemu-before.txt"
qemu-system-aarch64 --version > "$O/qemu-version.txt"
# Review the supplied tool and its usage before execution.
cat emu_boot_probe.py

tar -tzvf sample.fw > "$W/outer.txt"
tar --no-same-owner -xzf sample.fw -C "$W"
(
  set -e
  cd "$W"
  mkdir rootfs payload
  tail -c +65 image/smg200_initrd | gzip -dc > disk
  for x in fs fs_upd; do
    gzip -dc "image/smg200_$x" > "$x"
    tar -xpf "$x" -C payload --no-same-owner
  done
  debugfs -R 'rdump / rootfs' disk > "$O/extract.log" 2>&1
  test -s rootfs/bin/busybox
  python - <<'PY'
import zlib
d=open("image/smg200_kernel","rb").read()
pos=d.index(b"IKCFG_ST")
open("vendor.config","wb").write(zlib.decompress(d[pos+8:],31))
PY
)
set +e # the probe and the bounded stock run have expected nonzero exits
(
  date -Is
  sha256sum sample.fw
  file sample.fw
  cat "$W/outer.txt"
  cd "$W"
  cat image/buildinfo
  file image/* disk fs fs_upd
  strings image/smg200_devtree | head -5
  strings image/smg200_kernel | grep -m1 'Linux version '
  grep -E '^CONFIG_(BLK_DEV_RAM|VIRTIO|DEVTMPFS|SERIAL_AMBA_PL011|EXT[234]_FS|ARM_GIC|RD_GZIP)' vendor.config
  echo "ext2 /dev (before rdump)"
  debugfs -R "ls -l /dev" disk
  ls -l rootfs/sbin/init
  for f in rootfs/bin/busybox payload/fs/{mgapp,webspp,libwebs.so,msgcore,cfgmngr,networkd,sysmon}; do
    file "$f"
    readelf -h "$f"
    readelf -d "$f" | grep NEEDED
  done
  echo "Extracted filesystem layout"
  find rootfs payload -printf '%M %s %p -> %l\n' | sort -k3
  for f in fs fs_upd payload/fs/{webs.tar.gz,app.tar,rclnt.tar.gz,clish/*.tar.gz}; do echo "== $f =="; tar -tvf "$f"; done
) > "$O/layout.txt" 2>&1
(
  cd "$HOME/IotAgentQemu" || exit 2
  ~/.conda/envs/iotverify/bin/python "$BASE/emu_boot_probe.py" --help > "$O/probe-help.txt"
  ~/.conda/envs/iotverify/bin/python "$BASE/emu_boot_probe.py" --rootfs "$W/rootfs" --probe "GET /" --json "$O/boot.json" > "$O/boot.log" 2>&1
  echo "$?" > "$O/boot.exit"
)
if test ! -s "$O/boot.json" && python -m json.tool "$O/boot.log" >/dev/null 2>&1; then cp "$O/boot.log" "$O/boot.json"; fi
python - <<'PY'
from pathlib import Path
import os, json
out = Path(os.environ["O"])
j = out/"boot.json"
if not j.exists():
    d = {"source":"manual summary from boot.log, not produced by emu_boot_probe.py",
         "outcome":"ProbeException", "host_port":None, "probes":[],
         "exit":int((out/"boot.exit").read_text()), "error":(out/"boot.log").read_text().splitlines()[-1]}
    j.write_text(json.dumps(d,indent=2)+"\n")
PY
tail -c +65 "$W/image/smg200_initrd" > "$W/stock.gz"
timeout -k 4s 35s qemu-system-aarch64 -name B09-28-stock -machine virt,highmem=off,gic-version=2 -cpu cortex-a72 -accel tcg -m 1024M -smp 2 -nodefaults -display none -no-reboot -monitor none -serial stdio -nic none -kernel "$W/image/smg200_kernel" -initrd "$W/stock.gz" -append 'console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 root=/dev/ram0 rw rootfstype=ext2 panic=1' < /dev/null > "$O/stock.log" 2>&1
echo "$?" > "$O/stock.exit"
set -e
(cd "$W" && python "$O/make_disk.py") > "$O/make_disk.log" 2>&1
(
 set -e
 cd "$W"
 cp disk observed.ext2
 chmod 700 "$O/guest-init.sh"
 debugfs -w -R "write $O/guest-init.sh /lab-init" observed.ext2
 debugfs -w -R 'set_inode_field /lab-init mode 0100755' observed.ext2
 debugfs -w -R 'set_inode_field /lab-init uid 0' observed.ext2
 debugfs -w -R 'set_inode_field /lab-init gid 0' observed.ext2
 debugfs -R 'stat /lab-init' observed.ext2
 gzip -1c observed.ext2 > observed.gz
) > "$O/initrd.log" 2>&1
python "$O/run_vm.py" run1
(
 set -e
 cd "$W"
 cp disk observed.ext2
 chmod 700 "$O/guest-init2.sh"
 debugfs -w -R "write $O/guest-init2.sh /lab-init" observed.ext2
 debugfs -w -R 'set_inode_field /lab-init mode 0100755' observed.ext2
 debugfs -w -R 'set_inode_field /lab-init uid 0' observed.ext2
 debugfs -w -R 'set_inode_field /lab-init gid 0' observed.ext2
 debugfs -R 'stat /lab-init' observed.ext2
 gzip -1c observed.ext2 > observed.gz
) > "$O/initrd2.log" 2>&1
python "$O/run_vm2.py" run2
tcpdump -n -tttt -r "$W/nic-headers.pcap" 'arp or tcp port 80' > "$O/run2/forwarding.txt" 2>&1
(
  cd "$W"
  grep -nE 'sysinit:|respawn:/usr/bin/smg/(msgcore|cfgmngr|mgapp|networkd|webspp|swctrl|sysmon)' rootfs/etc/inittab
  grep -nE 'rc.emmc|rc.restore|rc.params|mknod /dev/\$DEVNAME|interfaces start' rootfs/etc/init.d/rcS
  grep -nE 'mount -t ext4' rootfs/etc/init.d/rc.emmc
  grep -nE '/tmp/fs|install' rootfs/etc/init.d/rc.params
  grep -nE 'webs|mgapp' payload/fs/install
  grep -nE '^(IPADDR|NETMASK|GATEWAY)=' rootfs/etc/config/network
  grep -nE '(Label: eth|Web: yes|Web_port|IPv4_addr|IPv4_netmask|IPv4_gateway)' rootfs/etc/config/cfg.yaml | head -15
  grep -nE 'SUPPORTED_SUBSTRATE_ARCHES:' "$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness/resource_closure.py"
) > "$O/boot-chain.txt"
(
 set -e
 cd "$W"
 cp disk observed.ext2
 chmod 700 "$O/guest-init3.sh"
 debugfs -w -R "write $O/guest-init3.sh /lab-init" observed.ext2
 debugfs -w -R 'set_inode_field /lab-init mode 0100755' observed.ext2
 debugfs -w -R 'set_inode_field /lab-init uid 0' observed.ext2
 debugfs -w -R 'set_inode_field /lab-init gid 0' observed.ext2
 debugfs -R 'stat /lab-init' observed.ext2
 gzip -1c observed.ext2 > observed.gz
) > "$O/initrd3.log" 2>&1
python "$O/run_vm3.py" run3
tcpdump -n -tttt -r "$W/nic3.pcap" 'arp or tcp port 80' > "$O/run3/forwarding.txt" 2>&1
tcpdump -n -tttt -r "$W/nic3.pcap" 'icmp or arp or tcp port 80' > "$O/run3/icmp-http.txt" 2>&1
(
 set -e
 cd "$W"
 cp disk observed.ext2
 chmod 700 "$O/guest-init4.sh"
 debugfs -w -R "write $O/guest-init4.sh /lab-init" observed.ext2
 debugfs -w -R 'set_inode_field /lab-init mode 0100755' observed.ext2
 debugfs -w -R 'set_inode_field /lab-init uid 0' observed.ext2
 debugfs -w -R 'set_inode_field /lab-init gid 0' observed.ext2
 debugfs -R 'stat /lab-init' observed.ext2
 gzip -1c observed.ext2 > observed.gz
) > "$O/initrd4.log" 2>&1
python "$O/run_vm4.py" run4
tcpdump -n -tttt -r "$W/nic4.pcap" 'icmp or arp or tcp port 80' > "$O/run4/forwarding.txt" 2>&1
for f in console.log observations.log netstat.txt ss.txt ps.txt interfaces.txt guest-http.txt app.txt host-ss.txt probes.txt run.json; do
    cp "$O/run4/$f" "$O/$f"
done
(
  cd "$O"
  sha256sum console.log observations.log netstat.txt ss.txt ps.txt interfaces.txt guest-http.txt app.txt host-ss.txt probes.txt run.json run4/curl-* > evidence.sha256
)
