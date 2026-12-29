# B04-27 — updater PoC run (full-system QEMU), 2026-12-29 04:35:06–04:36:15 CST

Recorded run of `poc/emu/run_poc.sh` from a clean `_work/` with the final scripts. It extends the boot baseline in
`../README_run.md` (that pass reached the vendor init chain and a serial shell but had no update PoC).

**Result.** The unmodified vendor updater `/usr/bin/rk_ota` flashed a re-packed `update_ota.tar` whose
`system.img` contains one extra init script, switched the A/B metadata to that slot, and the injected script ran
as uid 0 when that slot was booted. A script dropped on the writable `userdata` partition also ran as uid 0 at
the next boot.

| Step | Files | What happened |
| --- | --- | --- |
| build | `lab_build.log`, `poc_package_build.log` | vendor images extracted; `S19poc` injected into a copy of `system.img` (debugfs); tar rebuilt (`uboot.img`/`boot.img` byte-identical to the vendor files); initramfs = vendor busybox + kernel modules + `preinit` + package; lab disks |
| VM 1 "flash" | `flash_qemu.cmd`, `console_flash.log`, `flash_*.txt`, `flash_result.json`, `flash_serial-input.txt` | root = vendor `system.img` (copy), userdata = blank ext4, stand-ins for `system_a`, `system_b`, `misc`; serial root shell at +15 s; `rk_ota --misc=update --tar_path=/root/poc/update_ota_poc.tar --partition=system` → `Write ... into /dev/block/by-name/system_b successfully.`, `rk_ota rc=0` |
| host check | `host_check_flash.txt` | `system_b[0:49713152]` == tampered `system.img` (sha256 `64d9fcb2…`); vendor image `bba3071f…`; `system_a` untouched; inode 1119 only in the flashed image; `misc` record rewritten (slot B priority 15, crc32 `0x20c0dc9e`) |
| VM 2 "boot" | `boot_qemu.cmd`, `console_boot.log`, `boot_*.txt`, `boot_result.json` | root = the flashed stand-in; `[PoC-B04-27] injected /etc/init.d/S19poc executed as uid=0 on JetKVM` (line 213); `[PoC-B04-27-ud] /userdata/init.d/S01poc executed as uid=0` (line 232) |

## Lab setup
- `qemu-system-arm -M virt -cpu cortex-a15 -smp 1 -m 768M -accel tcg` (QEMU 10.2.1), kernel
  `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`; modules `virtio_mmio`, `virtio_blk`, `failover`,
  `net_failover`, `virtio_net`, `crc16`, `crc32c_generic`, `mbcache`, `jbd2`, `ext4` (the ext4 ones from Debian
  `linux-image-6.1.0-50-armmp_6.1.176-1_armhf.deb`, sha256 `ddd1d8dd0c6beabb9eb96bcfab26549eb30c63331bae31de481ffae4af0e982a`).
- `preinit` (`poc/emu/preinit`) loads the modules, maps the root and userdata virtio disks to `/dev/mmcblk0p8` and
  `/dev/mmcblk0p10` (what the vendor `S20linkmount` expects), copies the PoC package into `/root/poc/` of the lab
  root, then `switch_root`s to the unmodified vendor `/init`.
- Inside the guest the PoC re-points three symlinks created by the vendor script to lab disks:
  `/dev/block/by-name/system_a -> /dev/vdc`, `system_b -> /dev/vdb`, `misc -> /dev/vda` (`flash_labmap.txt`,
  `flash_byname.txt`). `misc` was initialised with a valid 32-byte `AB0` record at offset 2048 (slot A priority 15,
  slot B priority 14). `rk_ota` itself was not modified or wrapped.
- Everything the vendor boot chain does is unchanged; it still fails on the application that is not shipped:
  `chmod: /userdata/jetkvm/bin/jetkvm_app: No such file or directory`.
- `rk_ota --misc=display` exits with code 2 in this build although it prints the A/B record (`flash_misc_before.txt`,
  `flash_misc_after.txt`). The record offered before the update had a stored CRC32 of 0 (calculated `818bdcc8`) and
  was accepted, i.e. that CRC is not validated on read.

## Order of the captured files
`console_flash.log` / `console_boot.log` are the raw serial byte streams (CRLF, ANSI colour); the `flash_*.txt`
and `boot_*.txt` files are the outputs captured between `__BEGIN_<name>__` / `__END_<name>__` markers, in the order
the commands were sent (`*_serial-input.txt`). Paths inside the files were shortened (`_work/…`, `<report_dir>/…`).

## Static evidence produced in the same pass
`static_verify.txt` (`poc/verify_static.py`), `rk_ota_evidence.txt` (imports, strings, call targets per function),
`rk_ota_writepath.dis`, `rk_ota_miscupdate.dis`, `rk_ota_checkdata.dis` (`poc/emu/rk_ota_disasm_annot.py`).

## Reproduce
See `poc/README.md`. One VM at a time; both VMs powered off by themselves (`qemu_exit` 0 in `*_result.json`);
`pgrep -a qemu-system | grep B04-27` is empty.
