#!/usr/bin/env bash
# B01-09 (AVM FRITZ!Box 7530 / FRITZ!OS 08.26) - Level-2 emulation matrix.
#
# Drives the UNMODIFIED vendor verifier libfwupdate.so::signature_check() (the call
# usr/bin/fwupdate makes at 0x48c8 / 0x4d20 before call_install_file at 0x4c40) with
# qemu-arm inside a bubblewrap jail whose / is the extracted vendor rootfs (read-only).
#
# usage: run_sigcheck.sh <rootfs_dir> <lab_dir> <poc_dir> <log_file>
#   rootfs_dir : unsquashfs tree of var/tmp/filesystem.image (must hold mnt/var/signature
#                = the genuine 128-byte ./var/signature of the update image)
#   lab_dir    : scratch dir, gets the harness, qemu-arm, key and signature variants
set -u
ROOTFS=$(readlink -f "$1"); LAB=$(readlink -f "$2"); POC=$(readlink -f "$3"); LOG=$(readlink -f "$4")
[ -d "$ROOTFS/lib" ] && [ -f "$ROOTFS/mnt/var/signature" ] || { echo "bad rootfs/lab" >&2; exit 2; }
mkdir -p "$LAB"; : > "$LOG"
GEN_540=540cda0fae5791801857aaf84fbc86ee      # fwstream sigcrc of the genuine image
# sigcrc values the vendor fwstream computed for the single-byte tampered images
T_INSTALL=24e99a5a982f7c61e410847be191c337
T_FILESYS=39924ca583c83a8c78a01302b7273933
T_KERNEL=f0da21aaab20846c4ee3c46268287c82

log() { printf '%s\n' "$*" | tee -a "$LOG"; }
run() { # run <label> <sigcrc-hex|-> <signature file in lab> [extra bwrap args...]
  local label=$1 hex=$2 sigf=$3; shift 3
  log "--- $label"
  log "\$ bwrap --unshare-all --ro-bind <rootfs> / --dev /dev --bind <lab> /mnt $* -- \\"
  log "      /mnt/qemu-arm -L / /mnt/sigcheck_harness $hex /mnt/$sigf"
  bwrap --unshare-all --die-with-parent --new-session --ro-bind "$ROOTFS" / --dev /dev --bind "$LAB" /mnt "$@" -- \
      /mnt/qemu-arm -L / /mnt/sigcheck_harness "$hex" "/mnt/$sigf" 2>&1 | tee -a "$LOG"
  log "    exit=${PIPESTATUS[0]}"
}

log "== B01-09 vendor signature_check() under qemu-arm (bwrap jail, read-only vendor rootfs) =="
log "rootfs lib: $(sha256sum "$ROOTFS/lib/libfwupdate.so.0.0.0" | cut -c1-64)  lib/libfwupdate.so.0.0.0"
log "harness    : $(sha256sum "$LAB/sigcheck_harness" | cut -c1-64)  sigcheck_harness (poc/sigcheck_harness.c)"
log "genuine sig: $(sha256sum "$ROOTFS/mnt/var/signature" | cut -c1-64)  var/signature (128 bytes)"
log ""
run "A  genuine image: fwstream sigcrc + vendor signature"            "$GEN_540"   var/signature
run "B  1 byte of ./var/install changed, vendor signature kept"       "$T_INSTALL" var/signature
run "C  1 byte of filesystem.image changed, vendor signature kept"    "$T_FILESYS" var/signature
run "D  1 byte of kernel.image changed, vendor signature kept"        "$T_KERNEL"  var/signature
run "E  31-char (malformed) sigcrc: digest not updated"               "${GEN_540:0:31}" var/signature
run "F  genuine sigcrc, signature file truncated to 127 bytes"        "$GEN_540"   sig_127.bin
run "G  genuine sigcrc, signature file with 1 extra byte (129)"       "$GEN_540"   sig_129.bin
run "H  genuine sigcrc, 1 byte of the signature flipped"              "$GEN_540"   sig_flip.bin
run "I  genuine sigcrc+signature, but key1 hidden (empty file): keys 2/3 do not match" "$GEN_540" var/signature \
    --ro-bind "$LAB/empty.bin" /etc/avm_firmware_public_key1
run "J  TEST-key signed image (forged signature), genuine device keys" "$T_INSTALL" sig_forged.bin
run "K  TEST-key signed image, key1 REPLACED by the test public key (trust-anchor demo)" "$T_INSTALL" sig_forged.bin \
    --ro-bind "$LAB/test_key.pub" /etc/avm_firmware_public_key1
log ""
log "== summary: case -> exit status (0 = signature valid, 1 = rejected) =="
grep -E '^--- |exit=' "$LOG" | paste - - | sed 's/\t/  /' | tee -a "$LOG" >/dev/null
