#!/bin/bash
# B08-22 PoC, Level 1 (full-system QEMU), step 1: build the initramfs = vendor rootfs + /lab + /init.
#   usage: build_l1.sh <work_dir>          (nothing outside <work_dir> is written)
# Needs: conda env iotverify (python, unsquashfs), clang + lld, go, squashfs image inside QGenie_Recovery.zip.
set -euo pipefail
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH
W="$1"; S="$(cd "$(dirname "$0")" && pwd)"; P="$(cd "$S/.." && pwd)"
PY=$HOME/.conda/envs/iotverify/bin/python
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_08/qnap/QGenie_Recovery.zip
MODS=/home/tangzhizhuo/datasets/kernels/malta_419_modules
HARNESS=$HOME/IotAgentQemu/experiments/mvp_guardrailed_harness
L="$W/l1"; rm -rf "$L"; mkdir -p "$L/zip" "$L/lab/mtd" "$W/tmp" "$W/gocache" "$W/gomod" "$W/go"
export TMPDIR="$W/tmp" GOTMPDIR="$W/tmp" GOCACHE="$W/gocache" GOMODCACHE="$W/gomod" GOPATH="$W/go" GOFLAGS="-p=4" \
       GOTELEMETRY=off GOENV=off PYTHONDONTWRITEBYTECODE=1

echo "## firmware: $FW"
echo "## sha256:   $(sha256sum "$FW" | cut -d' ' -f1)"
"$PY" -I "$S/unpack_fw.py" "$FW" "$L"                      # -> $L/zip/QGenie_Recovery.bix, $L/rootfs.squashfs
unsquashfs -q -no-xattrs -d "$L/rootfs" "$L/rootfs.squashfs" > "$L/unsquashfs.log" 2>&1 || true
test -x "$L/rootfs/usr/sbin/httpd"
echo "## rootfs:   $(grep -E '^created' "$L/unsquashfs.log" | tr '\n' ' ') (device nodes need root and are not needed)"
echo "## vendor binaries: httpd $(md5sum < "$L/rootfs/usr/sbin/httpd" | cut -c1-32) upgraded $(md5sum < "$L/rootfs/usr/sbin/upgraded" | cut -c1-32) ezpup $(md5sum < "$L/rootfs/usr/sbin/ezpup" | cut -c1-32) mtd $(md5sum < "$L/rootfs/sbin/mtd" | cut -c1-32)"

echo "## forged update files (poc/mkfw.py)"
"$PY" -I "$P/mkfw.py" "$L/fw" "$L/zip/QGenie_Recovery.bix" | tee "$L/fw.list.txt"
cp "$L/fw/attack_s.bin" "$L/lab/fw_attack.bin"           # POSTed to /upgrade.cgi by run_l1.py (16.6 KB: fast under TCG)
"$PY" -I -c 'import sys,hashlib; p=open(sys.argv[1],"rb").read(); open(sys.argv[2],"w").write(hashlib.md5(p).hexdigest())' "$L/fw/attack_s.plain" "$L/attack.plain.md5"

echo "## mtdshim.so (flash back-end, poc/emu/mtdshim.c)"
clang --target=mipsel-linux-gnu -march=mips32 -mabi=32 -EL -nostdlib -fno-builtin -fno-stack-protector -fPIC -shared \
      -fuse-ld=lld -Wl,-soname,mtdshim.so -Wl,-z,noseparate-code -Wl,--no-rosegment -Wl,-z,norelro \
      -Wl,-z,max-page-size=65536 -Wl,-z,common-page-size=4096 -Wl,--build-id=none -o "$L/lab/mtdshim.so" "$S/mtdshim.c"

echo "## NVRAM: the live harness' guest bus daemon + nvram shim (same components as the baseline boot)"
( cd "$HARNESS/guest_busd" && GOOS=linux GOARCH=mipsle GOMIPS=softfloat CGO_ENABLED=0 GOPROXY=off GOSUMDB=off GOWORK=off \
    go build -trimpath -ldflags '-s -w' -o "$L/lab/busd" . )
sed 's|"/var/nvram_socket"|"/lab/nvram_socket"|g' "$HARNESS/guest_nvram_shim/libnvram_busd.c" > "$W/nvram.c"
printf '/* volatile emulation of the EZPacket force-set operation */\nint nvram_fset(const char *name,const char *value){return nvram_set(name,value);}\n' >> "$W/nvram.c"
clang --target=mipsel-linux-gnu -mabi=32 -msoft-float -fuse-ld=lld -ffreestanding -shared -fPIC -nostdlib -O2 \
      -Wl,--hash-style=sysv -Wl,-soname,labnv.so -o "$L/lab/labnv.so" "$W/nvram.c"
cp "$MODS/mii.ko" "$MODS/pcnet32.ko" "$L/lab/"

echo "## /proc/mtd of the device: mtd_partitions[] of the vendor kernel (9 entries x 40 bytes at 0x3be8f8 of the decompressed kernel)"
cat > "$L/lab/proc_mtd" <<'EOT'
dev:    size   erasesize  name
mtd0: 01000000 00010000 "ALL"
mtd1: 00030000 00010000 "Bootloader"
mtd2: 00010000 00010000 "Config"
mtd3: 00010000 00010000 "Factory"
mtd4: 00f90000 00010000 "linux"
mtd5: 00cc0000 00010000 "rootfs"
mtd6: 00100000 00010000 "datafs"
mtd7: 00010000 00010000 "nvram"
mtd8: 00010000 00010000 "nvram_backup"
EOT
: > "$L/lab/proc_modules"                                # the vendor kernel has all drivers built in
cp "$S/observe.sh" "$L/lab/observe.sh"; cp "$S/init.sh" "$L/init"; chmod 755 "$L/lab/observe.sh" "$L/init"
"$PY" -I "$S/mkinitramfs.py" "$L/rootfs" "$L/lab" "$L/init" "$L/initramfs.cpio.gz" "$L/initramfs.manifest.txt"
echo "## initramfs: $(stat -c %s "$L/initramfs.cpio.gz") bytes gzip; newc $(tail -1 "$L/initramfs.manifest.txt")"
