#!/bin/bash
# jail_build.sh <ramdisk-root> <squashfs-root(image.cfs)> <xh> <jail-dir>
# Assembles a scratch root for qemu-arm: ramdisk (initrd, mtd2) as /, SquashFS (image.cfs, mtd3) as
# /usr/local/modules (this is how the device mounts them), /bin/sh replaced by a shebang shim to xh,
# PATH shims for the external tools upload_firmware calls by name.
set -euo pipefail
RD=$1 SQ=$2 XH=$3 J=$4
rm -rf "${J:?}"; mkdir -p "$J"
cp -a "$RD/." "$J/"
rm -rf "$J/usr/local/modules"; cp -a "$SQ" "$J/usr/local/modules"
rm -f "${J:?}/bin/sh"; printf '#!/xh /bin/busybox:sh\n' > "$J/bin/sh"; chmod 755 "$J/bin/sh"
mkdir -p "$J/ev" "$J/poc/bin" "$J/var/tmp" "$J/run" "$J/tmp" "$J/proc" "$J/sys" \
	"$J/usr/local/upload" "$J/usr/local/config" "$J/usr/local/tmp" "$J/var/run" "$J/var/log"; : > "$J/xh"; : > "$J/image.bin"
for t in flash_eraseall nandwrite nanddump chmod mv uname; do
	[ -e "$J/usr/bin/$t" ] && printf '#!/xh /usr/bin/%s:%s\n' "$t" "$t" > "$J/poc/bin/$t" || printf '#!/xh /bin/%s:%s\n' "$t" "$t" > "$J/poc/bin/$t"; chmod 755 "$J/poc/bin/$t"
done
printf '#!/xh /bin/busybox:busybox\n' > "$J/poc/bin/busybox"                     # for the driver shell
printf '#!/xh /usr/local/modules/usrsbin/upload_firmware:upload_firmware\n' > "$J/poc/bin/upload_firmware"
chmod 755 "$J/poc/bin/busybox" "$J/poc/bin/upload_firmware"
echo "jail: $(find "$J" | wc -l) entries"
