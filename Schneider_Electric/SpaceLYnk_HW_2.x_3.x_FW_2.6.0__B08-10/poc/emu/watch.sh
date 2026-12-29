#!/bin/ash
# B08-10 lab watcher (NOT vendor code). Runs as `ash`, which sysupgrade's kill_remaining()
# leaves alive, and uses shell built-ins only, so it keeps working after the vendor erase
# step has deleted every binary of the old rootfs.
# After the vendor pivot_root every process of the boot has the upgrade ramfs as /, and the
# rootfs partition being rewritten is /mnt for this shell as well. The marker file exists
# only in the attacker-forged image.
export PATH=/bin:/usr/bin:/usr/sbin
delay() {
  # busy-wait: no external binary and no timer fd is needed after the vendor erase step
  x=0; while [ $x -lt 90000 ]; do x=$((x+1)); done
}
i=0; hits=0; erased=0
echo "LAB-WATCH: watching the rootfs partition (/mnt after the vendor pivot_root)"
while [ $i -lt 1200 ]; do
  if [ -e /mnt/etc/B08-10_POC_MARKER ]; then
    if [ $hits -eq 0 ]; then
      echo "LAB-WATCH: sysupgrade extracted the FORGED rootfs into the rootfs partition"
      echo "LAB-WATCH:   vendor binaries erased (/mnt/bin/busybox gone: $([ -e /mnt/bin/busybox ] && echo no || echo yes), /mnt/sbin/fwsplit gone: $([ -e /mnt/sbin/fwsplit ] && echo no || echo yes))"
      read -r m < /mnt/etc/B08-10_POC_MARKER
      echo "LAB-WATCH:   /etc/B08-10_POC_MARKER = $m"
    fi
    hits=$((hits+1))
    cnt=0; for f in /mnt/etc/*; do cnt=$((cnt+1)); done
    tot=0; for f in /mnt/*; do tot=$((tot+1)); done
    echo "LAB-WATCH:   forged rootfs: top-level entries=$tot, /etc entries=$cnt"
  elif ! [ -e /mnt/bin/busybox ] && [ -e /mnt/root ] && [ $erased -eq 0 ]; then
    erased=1
    echo "LAB-WATCH: vendor rootfs erased by sysupgrade; left in the rootfs partition: $(echo /mnt/*)"
  fi
  [ $hits -ge 4 ] && break
  delay 1; i=$((i+1))
done
echo "LAB-WATCH: done (observations of the forged rootfs: $hits)"
delay 600
