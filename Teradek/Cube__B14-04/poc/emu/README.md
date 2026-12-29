# B14-04 PoC - emulation scripts (Teradek Cube 7.3.14r29337)

Reproduces the `## Emulation Verification` section of the report (`image/6_emulation.png`, `image/7_emulation.png`).
Nothing here touches the firmware file, other report directories or real devices; all scratch output goes to a
work directory (default `<report_dir>/_work`, delete it afterwards).

Environment (analysis server): `qemu-arm` 10.2.1, `qemu-system-arm`, squashfs-tools (`~/.conda/envs/iotverify/bin`),
Go (`~/.local/go/bin`), the IotAgentQemu harness (`~/IotAgentQemu`) and its ARM kernel
(`~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`).

## Level 2 - the unmodified vendor updater under qemu-arm (used for the report)

```sh
RD=/home/tangzhizhuo/FirmwareUpdateAudit/cve_reports/Teradek/Cube__B14-04 ; W=$RD/_work
$RD/poc/emu/jail_build.sh $W                 # 3 SquashFS images + the jail (vendor rootfs from nand-rootfs.tgz + /emu helpers)
for n in official attack tampered; do $RD/poc/emu/jail_run.sh $W $n; done
cat $W/l2/attack.out $W/l2/attack.err        # stdout / stderr of the jail run; .rc = exit status of the namespace
$RD/poc/emu/make_transcript.py $W $RD        # transcripts (verbatim lines from the .out/.err logs) + shot specs
python3 /home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py $W/l2/shot6.json   # -> image/6_emulation.png
python3 /home/tangzhizhuo/FirmwareUpdateAudit/tools/shot/shot.py $W/l2/shot7.json   # -> image/7_emulation.png
rm -rf $W                                    # and remove the *.html files shot.py leaves next to the PNGs
```

What the scripts do:

- `jail_build.sh`: extracts the firmware (SquashFS) and its `nand-rootfs.tgz`; builds `official.bin` (copy of the
  vendor file), `attack.bin` (the PoC layout: `signature.lst` = `./signed.bin`, the 15 official files concatenated in
  manifest order; genuine `signature.bin`; an unsigned `install` marker script; a 4,096-byte junk `nand-rootfs.tgz`)
  and the control `tampered.bin` (official layout, `install` modified). The images are reproducible
  (`attack.bin` sha256 `75ab9e9c550096b7841e022754bca15987bbf404449cb26c343a59683fea6ee7`).
  Then it stages the jail: the vendor rootfs plus `/emu/` with `qemu-arm`, the trampoline `xh` and `case.sh`.
- `xh.go`: static x86-64 helper, the only non-vendor code that runs in the jail besides qemu-arm.
  The container has no `binfmt_misc`, so every vendor executable in the scratch copy of the rootfs is replaced by a
  symlink to `xh`, which execs `qemu-arm -L /` on the byte-identical vendor file (`/emu/real/<path>`) or the matching
  busybox applet. `xh` also stands in for the two device-only operations: `mount -o loop <image> <dir>` becomes a
  bind mount of the host `unsquashfs` extraction of that image file (sha256 checked against the extraction record),
  `umount` is real, `losetup -d` is a no-op.
- `jail_run.sh` / `jail_inner.sh`: `unshare --user --map-root-user --mount --pid --fork --net` (uid 0 in private
  namespaces), `/proc` and `/dev` bound in, tmpfs on `/tmp`, `/data`, `/var/run`, `/data/upgrade.status` = `ready` as
  left by `upgrade_prepare()`; then `chroot <rootfs> /bin/sh /emu/case.sh <image>`.
- `case.sh` (run by the vendor busybox sh): mounts the image, runs the device-side verification command line of
  `upgrade.sh:233-234` with the vendor `openssl`, then executes `/sbin/fw_upgrade` with the option string of the web
  upload path and dumps `/data/upgrade.status`, `/data/upgrade.log`, `/data/upgrade`.

## Level 1 attempt - full-system boot (fails, kept for completeness)

```sh
$RD/poc/emu/l1_run.sh $W                    # after jail_build.sh; needs <work>/l2/payload/nand-rootfs.tgz
```

`l1_dump.py` calls `tools/emu/emu_boot_probe.py` on the untouched vendor rootfs and keeps the whole console;
`l1_probe.py` builds a static ARM stub (hand-assembled) that runs as PID 1 on the harness kernel and shows how
`svc #0x9000xx` (OABI-style) versus `svc #0` + r7 (EABI) syscalls are answered; `mkcpio.py` packs the initramfs.
