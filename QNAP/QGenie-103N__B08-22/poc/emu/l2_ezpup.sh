#!/bin/bash
# B08-22 PoC, Level 2 (qemu-user): run the UNMODIFIED vendor updater /usr/sbin/ezpup on the forged update files.
#   usage: l2_ezpup.sh <rootfs> <fw_dir> <out_dir>        (fw_dir = output of poc/mkfw.py)
# ezpup is started with qemu-mipsel -L <rootfs>; its popen("mtd verify - > /tmp/mtd.verify", "w") and
# popen("mtd write - linux", "w") reach the UNMODIFIED vendor /sbin/mtd through a host wrapper script of the same name
# that runs it under qemu-mipsel too, and that keeps a copy of everything ezpup pumps into it (tee).  A private tmpfs
# on /tmp (user namespace) receives /tmp/mtd.verify.  Nothing of the firmware is modified; nothing is executed natively.
set -uo pipefail
R="$1"; F="$2"; O="$3"; mkdir -p "$O"; PY=$HOME/.conda/envs/iotverify/bin/python
cat > "$O/mtd" <<WRAP
#!/bin/bash
tee -a "\$L2_TEE" | exec /usr/bin/qemu-mipsel -L $R $R/sbin/mtd "\$@"
WRAP
chmod 755 "$O/mtd"
echo "# $(date -Is)  qemu-mipsel $(qemu-mipsel --version | head -1 | cut -d' ' -f2-4)"
echo "# vendor binaries: ezpup $(md5sum < $R/usr/sbin/ezpup | cut -c1-32)  mtd $(md5sum < $R/sbin/mtd | cut -c1-32)  libuClibc-0.9.29.so $(md5sum < $R/lib/libuClibc-0.9.29.so | cut -c1-32)"
echo "# command per case: qemu-mipsel -L $R -E PATH=$O:/sbin:/bin:/usr/sbin:/usr/bin $R/usr/sbin/ezpup <fw_dir>/<case>.bin"
for c in attack_s attack tampered badplat; do
  rm -f "$O/stream.bin"
  out="$(unshare -U -r -m --propagation private bash -c 'mount -t tmpfs tmpfs /tmp || exit 9; export L2_TEE="$4"; rm -f /tmp/mtd.verify /tmp/fw_incorrect;
        "$0" -L "$1" -E PATH="$2":/sbin:/bin:/usr/sbin:/usr/bin "$1/usr/sbin/ezpup" "$3"; rc=$?; echo "mtd.verify: '$(cat /tmp/mtd.verify 2>/dev/null)'"; exit $rc' \
        qemu-mipsel "$R" "$O" "$F/$c.bin" "$O/stream.bin" 2>&1 | tr -d '\000' | sed "s#$R#<rootfs>#g" | grep -a -v "ld.so.cache")"
  rc=${PIPESTATUS[0]}
  echo; echo "== $c.bin  ($(stat -c %s "$F/$c.bin") bytes, md5 $(md5sum < "$F/$c.bin" | cut -c1-32)) -> ezpup exit code $rc"
  echo "$out" | sed 's|^|   |'
  [ -s "$O/stream.bin" ] && "$PY" -I -c '
import sys
d = open(sys.argv[1], "rb").read(); p = open(sys.argv[2], "rb").read(); n = len(p)
ok = lambda b: "byte-identical to the forged plaintext image" if b == p else "DIFFERS from the forged plaintext image"
print("   stream 1 (-> mtd verify) %d bytes: %s" % (len(d[:n]), ok(d[:n])))
print("   stream 2 (-> mtd write)  %d bytes: %s" % (max(0, len(d) - n), ok(d[n:]) if len(d) > n else "(not reached)") if len(d) > n else "   stream 2 (-> mtd write): not reached (ezpup stopped after the failed verify)")' "$O/stream.bin" "$F/$c.plain"
done
