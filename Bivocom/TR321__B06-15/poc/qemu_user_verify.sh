#!/bin/bash
# B06-15 Bivocom TR321 - Level-2 (qemu-user) run of the vendor image checker.
# usage (from the report directory): bash poc/qemu_user_verify.sh [<TR321-B rootfs>] [<image dir>]
#   default rootfs   : _work/B/rootfs      (see poc/README.md step 1)
#   default image dir: _work/poc_img       (poc/make_poc.py tamper|truncate|rename + a copy named vendor.img)
R=${1:-_work/B/rootfs}
P=${2:-_work/poc_img}
run() {                                   # run <image> <platform>: vendor verify_image, unmodified
    out=$(qemu-mipsel -L "$R" "$R/usr/sbin/verify_image" "$P/$1.img" "$2" 2>&1); rc=$?
    printf '%s\n' "$out" | grep -v "ld.so.cache' is corrupt"      # uClibc loader notice about the device's ld.so.cache
    echo "[exit=$rc]"
}
echo "# $(date -Is) $(hostname): $(qemu-mipsel --version | head -n 1)"
echo "# vendor usr/sbin/verify_image (sha256 $(sha256sum "$R/usr/sbin/verify_image" | cut -c1-16)...) from $R, run with qemu-mipsel -L"
echo "# images: $(cd "$P" && for f in vendor tampered truncated renamed; do printf '%s=%s ' "$f" "$(md5sum $f.img | cut -c1-32)"; done)"
for f in vendor tampered truncated renamed; do
    echo
    echo "\$ qemu-mipsel -L $R $R/usr/sbin/verify_image $P/$f.img MT7628"
    run "$f" MT7628
done
echo
echo "# same vendor image, other second arguments (platform string)"
echo "\$ qemu-mipsel -L $R $R/usr/sbin/verify_image $P/vendor.img mt7628        # lower case"
run vendor mt7628
echo "\$ qemu-mipsel -L $R $R/usr/sbin/verify_image $P/vendor.img ''              # empty string"
run vendor ''
echo
echo "# syscalls of verify_image on the tampered image: the file is opened and read ONCE, 64 bytes"
echo "\$ qemu-mipsel -L $R -strace $R/usr/sbin/verify_image $P/tampered.img MT7628 2>&1 | grep -E 'tampered.img|,64\\)'"
qemu-mipsel -L "$R" -strace "$R/usr/sbin/verify_image" "$P/tampered.img" MT7628 2>&1 | grep -E 'tampered.img|,64\)' | sed "s#$PWD/##"
