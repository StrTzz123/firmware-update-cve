#!/bin/sh
# make_jail.sh <rootfs> <launcher-xl> [env_vars_file]
#
# Turns a scratch COPY of the extracted vendor rootfs into a qemu-user jail for the
# unmodified vendor updater /opt/app/bin/update (CVE report B03-25, Milesight NVR):
#   /tmp/qemu-aarch64        static x86-64 qemu-user (host tool)
#   /tmp/xl                  native exec trampoline (poc/emu/xl.c)
#   /bin/sh /bin/cat /bin/grep ... /bin/tar /bin/rm
#                            busybox links replaced by "#!/tmp/xl /bin/busybox:<applet>" shims,
#                            so the system()/popen() calls of the vendor updater can exec
#   /dev/mmcblk1p2           stand-in for the U-Boot environment partition (2 x 256 KiB, CRC32)
#   /dev/mmcblk1pN           stand-ins for the eMMC partitions (plain files)
#   /proc/partitions         plain file listing the fake eMMC partitions
# No vendor binary is modified.  env_vars_file: lines NAME=VALUE placed into the environment.
set -eu
R=$1; XL=$2; ENVF=${3:-/dev/null}

mkdir -p "$R/tmp" "$R/dev/shm" "$R/mnt/nand4" "$R/proc" "$R/lab"
cp /usr/bin/qemu-aarch64 "$R/tmp/qemu-aarch64"
cp "$XL" "$R/tmp/xl"; chmod 755 "$R/tmp/xl"
for d in bin usr/bin; do
for a in sh cat grep chmod tar rm umount sync sleep mkdir dd head strings ls awk tr cut sed mount; do
    { [ -L "$R/$d/$a" ] || [ -f "$R/$d/$a" ]; } || continue      # applet not in this image
    rm -f "${R:?}/${d:?}/${a:?}"
    printf '#!/tmp/xl /bin/busybox:%s\n' "$a" > "$R/$d/$a"
    chmod 755 "$R/$d/$a"
done
done
printf '#!/tmp/xl /bin/busybox:mount\n' > "$R/bin/mount.real"; chmod 755 "$R/bin/mount.real"

# Lab stand-ins for two steps of the fs partition install (nand_flash_write_fs_file runs
#   "mkfs.ext4 -F <dev>" and "mount -t ext4 <dev> /mnt/nand4" through /bin/sh).
# An unprivileged user namespace can neither format nor mount ext4, so mkfs.ext4 is a no-op
# and `mount -t ext4` binds a tmpfs on the mount point instead.  Everything else - including
# the vendor updater, its CRC checks and the tar extraction onto the mount point - is real.
[ -L "$R/bin/mount" ] && rm -f "${R:?}/bin/mount"
cat > "$R/bin/mount" <<'EOS'
#!/bin/sh
if [ "$1" = "-t" ] && [ "$2" = "ext4" ]; then
    echo "[lab] mount stand-in: tmpfs on $4 instead of ext4 $3"
    mkdir -p "$4"
    exec /bin/mount.real -t tmpfs tmpfs "$4"      # the real busybox mount applet via the trampoline
fi
exec /bin/mount.real "$@"
EOS
chmod 755 "$R/bin/mount"
rm -f "${R:?}/sbin/mkfs.ext4"
cat > "$R/sbin/mkfs.ext4" <<'EOS'
#!/bin/sh
echo "[lab] mkfs.ext4 stand-in for $* (no block device inside the jail)"
exit 0
EOS
chmod 755 "$R/sbin/mkfs.ext4"

# fake eMMC partition list (major 179, 1 MiB blocks; sizes are synthetic)
: > "$R/proc/partitions"
printf 'major minor  #blocks  name\n\n' >> "$R/proc/partitions"
i=1
for blks in 2048 512 8192 13312 13312 262144 262144 65536 65536 65536 262144; do
    printf '179 %d %d mmcblk1p%d\n' "$i" "$blks" "$i" >> "$R/proc/partitions"
    rm -f "${R:?}/dev/mmcblk1p${i:?}"
    dd if=/dev/zero of="$R/dev/mmcblk1p$i" bs=4096 count=1 status=none
    i=$((i+1))
done

# U-Boot environment partition: two redundant copies of 0x40000 bytes (as fw_env_open in the
# vendor updater reads them: copy 0 at offset 0, copy 1 at offset 0x40000).
# Each copy: u32 crc32 (LE, over bytes 5..0x40000), u8 flags = 1 (ACTIVE), "key=value\0"..., "\0"
python3 -I - "$R/dev/mmcblk1p2" "$ENVF" <<'PY'
import struct, sys, zlib
size = 0x40000
data = b""
for line in open(sys.argv[2]).read().splitlines():
    line = line.strip()
    if line and not line.startswith("#"):
        data += line.encode() + b"\0"
data += b"\0"
assert len(data) <= size - 5, len(data)
one = bytearray(size)
one[4] = 1                                        # ACTIVE_FLAG
one[5:5 + len(data)] = data
struct.pack_into("<I", one, 0, zlib.crc32(bytes(one[5:])) & 0xFFFFFFFF)
open(sys.argv[1], "wb").write(bytes(one) * 2)
print("env image: %d vars, %d data bytes, 2 x 0x%x -> %s" % (
    data.count(b"\0") - 1, len(data), size, sys.argv[1]))
PY
# hand-off for the vendor updater itself (a guest shell cannot exec a guest ELF directly)
printf '#!/tmp/xl /opt/app/bin/update\n' > "$R/lab/update"; chmod 755 "$R/lab/update"
echo "jail ready: $R"
