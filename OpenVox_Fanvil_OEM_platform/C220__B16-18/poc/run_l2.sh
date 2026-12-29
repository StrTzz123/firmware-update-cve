#!/bin/sh
# Level 2: run the firmware's own /lib/libota.so update code on the PoC packages (qemu-arm user mode).
# Each package runs in a bwrap jail whose /tmp is a private tmpfs, so the files the vendor updater
# stages (/tmp/kernel, /tmp/customer, /tmp/app, /tmp/LOGO, /tmp/partition_burning.sh,
# /tmp/ota_download_success) can be listed afterwards and never touch the host /tmp.
# usage: sh run_l2.sh <unpacked rootfs dir> <ota_check binary (build_ota_check.sh)> <dir with t1_vendor.z t2_*.z t3_*.z> <out transcript file>
R="$1"; BIN="$2"; IMG="$3"; OUT="$4"
mkdir -p "$(dirname "$OUT")"
TMP=$(mktemp)
{
echo "# host: $(uname -srm); $(qemu-arm --version | head -1)"
echo "# sha256($R/lib/libota.so) = $(sha256sum "$R/lib/libota.so" | cut -d' ' -f1)"
for n in t1_vendor t2_tampered_stale_crc t3_tampered_restamped; do
  echo
  echo "\$ qemu-arm -L $R $BIN $IMG/$n.z"
  echo "#   run inside: bwrap --bind / / --tmpfs /tmp --dev /dev --die-with-parent"
  bwrap --bind / / --tmpfs /tmp --dev /dev --die-with-parent -- sh -c '
     qemu-arm -L "$1" "$2" "$3" 2>&1; rc=$?
     echo "exit status: $rc"
     echo "--- files the vendor updater left in the jail /tmp:"
     ls -la /tmp | sed 1d
     if [ -f /tmp/partition_burning.sh ]; then echo "--- /tmp/partition_burning.sh:"; cat /tmp/partition_burning.sh; fi
     for f in kernel customer app LOGO; do
       if [ -f /tmp/$f ]; then
         echo "/tmp/$f: $(wc -c < /tmp/$f) bytes  sha256=$(sha256sum < /tmp/$f | cut -c1-64)"
         echo "   attacker marker(s): $(grep -abo "ATTACKER[A-Za-z0-9 /!-]*" /tmp/$f | tr "\n" ";")"
       fi
     done' sh "$R" "$BIN" "$IMG/$n.z" || echo "bwrap failed: $?"
done
} > "$TMP" 2>&1
# local paths are abbreviated in the transcript: $ROOTFS = unpacked firmware tree, $IMG = directory of the t1/t2/t3 packages, <user> = account name
# (the harness name is kept: ota_check = vendor libota.so as shipped, ota_check_flash = with poc/ota_flash_standin.c)
sed -E "s#$R#\\\$ROOTFS#g; s#$BIN#${BIN##*/}#g; s#$IMG#\\\$IMG#g; s#$(id -un)#<user>#g" "$TMP" > "$OUT"
rm -f "$TMP"
cat "$OUT"
