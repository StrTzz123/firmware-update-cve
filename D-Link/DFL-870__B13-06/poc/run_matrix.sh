#!/bin/bash
# Runs the real fwcore.cfx FPKG verifier (VA 0x1075CBA0) and entry installer (VA 0x1075D820)
# under qemu-i386 on each test package.
cd "$(dirname "$0")" || exit 1
PE=ext/fwcore.pe
FW=/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_13/dlink/D-Link-DFL-870-2.27.32.05-upgrade.img
cp -f "$FW" pkgs/pkg_official.img
run() {
  echo "=== case $1: $2"
  shift 2
  rm -f flash_*
  qemu-i386 ./emu_fwcore "$PE" "$@" 2>&1
  echo
}
compare() {
  echo "--- sha256 of the payloads inside $1 vs. the files written to the fake flash"
  python3 -I pkg_entries.py "$1" | while read -r name etype size sha; do
    [ "$etype" = "type=0" ] || continue
    [ -f "flash_$name" ] || continue
    have=$(sha256sum "flash_$name" | cut -d' ' -f1)
    if [ "$have" = "$sha" ]; then echo "MATCH   $name  $size bytes  sha256 $sha"; else echo "DIFFER  $name  package=$sha flash=$have"; fi
  done
  echo
}
echo "qemu-i386 --version: $(qemu-i386 --version | head -1)"
echo
run 1 "official upgrade image (package type 3, valid RSA-2048 signature) on vendor class 1 (D-Link NetDefendOS)" pkgs/pkg_official.img 1 DFL-870 NetDefendOS
run 2 "official image with ONE byte of fwcore.cfx flipped, CRC entry corrected (type 3, signature no longer valid)" pkgs/pkg_tampered_type3.img 1 DFL-870 NetDefendOS
run 3 "FORGED package: type 2, NO signature entry, CRC corrected, fwcore.cfx/fwloader.cfx/bootmenu.cfx replaced by attacker payloads" pkgs/pkg_forged_type2.fpkg 1 DFL-870 NetDefendOS
run 4 "FORGED package: type 3 with a garbage 256-byte signature entry (control)" pkgs/pkg_forged_type3_badsig.fpkg 1 DFL-870 NetDefendOS
run 5 "forged type-2 package (platform attribute 2 = D-Link) on vendor class 0 (Clavister)" pkgs/pkg_forged_type2.fpkg 0 DFL-870 NetDefendOS
run 6 "forged type-2 package (platform attribute 1 = Clavister) on vendor class 0 (Clavister)" pkgs/pkg_forged_type2_clavister_platform.fpkg 0 DFL-870 NetDefendOS
run 7 "FORGED package: unknown package type 7, NO signature entry (D-Link)" pkgs/pkg_forged_type7.fpkg 1 DFL-870 NetDefendOS
run 8 "forged type-2 package through the ENTRY INSTALLER (fwcore VA 0x1075D820), cOS file API replaced by a fake flash VFS" pkgs/pkg_forged_type2.fpkg 1 DFL-870 NetDefendOS install
compare pkgs/pkg_forged_type2.fpkg
run 9 "control: official type-3 package through the same entry installer" pkgs/pkg_official.img 1 DFL-870 NetDefendOS install
compare pkgs/pkg_official.img
