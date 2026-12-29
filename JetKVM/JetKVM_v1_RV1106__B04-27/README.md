# JetKVM v1 (RV1106) — Underlying `rk_ota` flasher and FIT/U-Boot boot chain lack cryptographic signature verification (`jetkvm_app` outer layer not in archive)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (physical UART console access; status `needs_review` because `jetkvm_app` remote delivery/verification was not included in the update archive) |
| Affected firmware | `update_ota.tar` — system version 0.2.8 (`uboot.img`, `boot.img`, `system.img`), release `v0.2.8` |
| SHA-256 | `fe8d636dbf2752ed7034eb0ded9ae3b9932cf286da5164bb144aef1dfb3a0f87` |
| Vendor | JetKVM |
| Product | JetKVM v1, Rockchip RV1106 (`/etc/jetkvm-sku` = `jetkvm-v2`) |
| Firmware ID | B04-27 |
| Report date | 2026-12-29 |

## Summary
Within the shipped JetKVM v1 system archive (`update_ota.tar`), neither the device-side flashing utility
`/usr/bin/rk_ota` nor the U-Boot/FIT boot chain performs cryptographic signature verification. `rk_ota` unpacks
the tar archive and writes each partition image to the inactive A/B slot with only a post-write MD5 read-back
comparison (`MD5(source) == MD5(partition)`), while `uboot.img` and `boot.img` carry empty FIT `signature` nodes,
the U-Boot control DTB embeds no public key, and `system.img` has no `dm-verity`/IMA protection. Note that the
outer management application `jetkvm_app` (responsible for network download, authentication and invoking `rk_ota`)
lives on `/userdata` outside `update_ota.tar` and could not be analysed here (`status: partially_confirmed`). In
full-system QEMU, invoking unmodified `/usr/bin/rk_ota` wrote a re-packed `system.img` to `system_b` (`rc=0`) and
updated the `misc` A/B metadata, and booting a second QEMU VM directly with the flashed `system_b` image as root
executed the injected init script as `uid=0` (U-Boot slot selection itself is not emulated). Additionally,
`/oem/usr/bin/RkLunch.sh` unconditionally executes `/userdata/init.d/S??*` and `/userdata/jetkvm/jetkvm_app.update`
as root from the writable data partition.

## Vulnerability Details
Paths are inside `system.img` (ext4) unless stated otherwise; `rk_ota` addresses are virtual (file offset + 0x10000).

**Update chain.** eMMC partitions per `/etc/init.d/S20linkmount:5-16`: `env`, `idblock`, `uboot_a/b`, `misc`, `boot_a/b`,
`system_a/b`, `userdata`. The archive holds exactly three regular files — no manifest, signature or checksum file.

**Stage 1 — flashing: `usr/bin/rk_ota`** (39,580 B, ARMv7-A hard-float, uClibc, stripped; started by the
application — no script in the image references it)
- Entry point: `rk_ota --misc=update --tar_path=<pkg> [--partition=<uboot|boot|system|all>] [--reboot]`.
  `main()` dispatches on `--misc` only; the handler at `0x15718` runs `tar -xf <pkg> -C /mnt/sdcard/rk_update`
  through `system()` (`0x15844`), calls the upgrade loop `0x150cc` (`<dir>/<name>.img` →
  `/dev/block/by-name/<name>_<slot>`), then `0x14d44` rewrites the A/B metadata.
- Per-partition updater `0x14e70`: `stat()` → `block_write` (`0x1427c`, raw copy of the image file to the block
  device) → `checkdata` (`0x14700`, called at `0x14fdc`) → `check %s ok.` → `remove()` → `Write %s into %s
  successfully.`
- `checkdata` computes the MD5 of the source file and of the bytes read back from the partition and compares the
  16 digest bytes (`cmp r3, #15` loop at `0x1477c-0x147e4`); only a mismatch (`MD5Check is error of %s`) aborts.
  This proves that the flash contains what the package contained — not that the package content is genuine.
- No cryptographic code: undefined symbols are libc/libgcc only (`open`, `read`, `write`, `lseek64`, `ioctl`,
  `mount`, `system`, `reboot`, …; `NEEDED` = `libgcc_s.so.1`, `libc.so.0`), and the call graph of the update path
  is file I/O, `system()`, sprintf/fprintf and two MD5 routines.
- A/B metadata: 32-byte record at offset 2048 of `misc`, magic `AB0\0` (`0x7c88`), slots
  `{priority, tries_remaining, successful_boot}` at +8/+12, "protected" by a CRC32 the tool computes itself.

![image](image/1.png)

**Stage 2 — boot: no trust anchor**
- `uboot.img` and `boot.img` are FIT images whose `/configurations/conf/signature` nodes declare
  `algo = "sha256,rsa2048"` (`padding = "pss"` in `boot.img`), `key-name-hint = "dev"` and `sign-images`, but have
  neither a `value` (the signature) nor `hashed-nodes`.
- The SHA-256 `hash` values of the FIT payloads travel inside the same image, so they detect corruption only.
  Nothing in `uboot.img` or `boot.img` covers `system.img`.
- The device tree U-Boot runs with (`uboot.img` `/images/fdt`, offset `0x2f200`) has 44 nodes and no `signature`
  key node: there is no public key on the device.
- `rollback-index = 0` in both FITs (the original analysis found no enforced rollback index); kernel 5.10.160 has
  no `dm-verity` (0 occurrences) and its `bootargs` carry no verity or IMA setting.

![image](image/2.png)

**Stage 3 — persistence primitives in the boot scripts**
- `/oem/usr/bin/RkLunch.sh:29-48` executes every `/userdata/init.d/S??*` script at boot (`$i start`, or sources
  `*.sh`); `:119-126` replaces the main application with `/userdata/jetkvm/jetkvm_app.update` whenever that file
  exists, then `chmod +x` and starts it. `/userdata` is a writable ext4 partition mounted at boot.
- `/oem/usr/bin/dropbear.sh:3-9` starts `dropbear -R -E` whenever `/userdata/jetkvm/devmode.enable` exists;
  `/etc/inittab:24` respawns `/bin/sh` (root, no login) on the serial console.

![image](image/3.png)

**Attacker model and preconditions.** Because `rk_ota` and the FIT/U-Boot artifacts enforce no signature check,
any actor able to invoke `rk_ota` or place startup files on `/userdata` bypasses boot/system integrity:
- **Verified local/privileged boundary (`6.7` `AV:L/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`, primary vector):** local
  access via the unauthenticated serial root shell (`/etc/inittab:24`), or a post-compromise privileged write
  primitive on `/userdata` (`/userdata/init.d/S??*`, `jetkvm_app.update`) or `rk_ota`, persists unsigned U-Boot,
  kernel and rootfs changes across resets.
- **Conditional network/admin OTA path (`6.6` `AV:N/AC:H/PR:H/UI:N/S:U/C:H/I:H/A:H`, unverified):** `jetkvm_app`
  is not shipped in `update_ota.tar`, so whether `jetkvm_app` enforces authentication, TLS pinning or client-side
  hash/signature checks before invoking `rk_ota` is unknown and cannot be assumed as `AV:N/PR:N`.

## Proof of Concept
1. **Build a re-packed package** (host; scripts in `poc/`, the firmware file is only read):
   `sh poc/build_poc_package.sh <update_ota.tar> /tmp/update_ota_poc.tar`
   copies the three members, injects `/etc/init.d/S19poc` (mode 0755, uid 0) into a copy of `system.img` with
   `debugfs -w`, and rebuilds the tar. `uboot.img`/`boot.img` stay byte-identical to the vendor files; nothing
   has to be re-signed because no signature exists. Recorded run (`poc_package_build.log`): package sha256
   `a8c7ce814362ff419292c33db1014ddc86f1d7eede945281ba3d56ce9220c9fa`, tampered `system.img` sha256
   `64d9fcb205be549e649c3c355be0264d951efd08f9a2770357e0d7aa08a05bec` (vendor `bba3071f9fa12bb6…`).
2. **Flash it with the vendor updater** in full-system QEMU (next section):
   `sh poc/emu/run_poc.sh <update_ota.tar> <kerneldir> <modulesdir> <report_dir>/_work <report_dir>/poc`.
   In the guest the tool is started as root exactly as the application would:
   `/usr/bin/rk_ota --misc=update --tar_path=/root/poc/update_ota_poc.tar --partition=system`
   (`--partition=system` limits the write to `system.img`; without it the same routine writes `uboot` and `boot`).
3. **On a real device** (not performed; no hardware was touched): copy the package to the device and run
   `/usr/bin/rk_ota --misc=update --tar_path=<pkg> --reboot` as root, or feed it to the application's update function.

## Emulation Verification
- **Level: full-system QEMU.** `qemu-system-arm -M virt -cpu cortex-a15 -smp 1 -m 768M -accel tcg` (QEMU 10.2.1),
  kernel Debian `vmlinuz-6.1.0-50-armmp` with the matching virtio-mmio/blk/net and ext4 modules, root file
  system = unmodified vendor `system.img` (lab copy), userland ARMv7-A hard-float uClibc, `/version` = 0.2.8.
  Inside the guest rootfs, the user-space init scripts (`/sbin/init → /etc/inittab → rcS → S20linkmount → S21appinit → RkLunch.sh`)
  run unmodified after the lab initramfs `/init` (`poc/emu/preinit`) mounts the selected virtio-blk root image and
  runs `switch_root` (U-Boot itself is bypassed in QEMU; `RkLunch.sh` only fails on the absent application:
  `chmod: /userdata/jetkvm/bin/jetkvm_app: No such file or directory`).
- **Lab adaptations** (everything else is vendor code): (1) the vendor 5.10.160 Rockchip kernel prints nothing on
  `virt` (`emulation_evidence/vendor.status`: 0 bytes in 15 s), so a generic kernel is used and the vendor kernel
  drivers fail to load (`invalid module format`); (2) eMMC partitions are replaced by virtio-blk disks — root, a blank ext4
  `userdata`, blank stand-ins for `system_a`/`system_b`, and a `misc` disk holding a valid `AB0` record (slot A
  active); (3) `/dev/block/by-name/{system_a,system_b,misc}` point at those disks and the PoC package is copied to
  `/root/poc/` before boot. One VM at a time, no network exposure (`restrict=on`).
- **Evidence**: `emulation_evidence/rk_ota_poc/` (raw console logs, guest captures, QEMU command lines, host check),
  run of 2026-12-29 04:35:06–04:36:15 CST.
- **Observed** — vendor `rk_ota` on the tampered package (`console_flash.log:363-381`):

```
[I/]RECOVERY tar path = /root/poc/update_ota_poc.tar
[I/]RECOVERY save path = /mnt/sdcard/rk_update
A/B-slot: A, successful: 1, tries-remain: 7
[I/]RECOVERY block_write src=/mnt/sdcard/rk_update/system.img dest=/dev/block/by-name/system_b.
[I/]RECOVERY MD5Check is ok for /dev/block/by-name/system_b
[I/]RECOVERY check /dev/block/by-name/system_b ok.
[I/]RECOVERY Write /mnt/sdcard/rk_update/system.img into /dev/block/by-name/system_b successfully.
rk_ota rc=0
```

![image](image/4_emulation.png)

- **Host side after power-off**: the first 49,713,152 bytes of the `system_b` stand-in are byte-identical to the
  tampered `system.img` (sha256 `64d9fcb2…`; `system_a` untouched), inode 1119 `/etc/init.d/S19poc` (0755) exists
  only in the flashed image, and `misc` now has slot B at priority 15 with the CRC32 `0x20c0dc9e` written by `rk_ota`.
- **Second QEMU boot directly mounting the flashed `system_b` disk image as root** (U-Boot A/B slot switching is not emulated): `[PoC-B04-27] injected /etc/init.d/S19poc executed as uid=0 on JetKVM`
  (`console_boot.log:213`). In the same boot the vendor `RkLunch.sh` also executed the script that the first run
  had dropped on the writable data partition: `[PoC-B04-27-ud] /userdata/init.d/S01poc executed as uid=0`
  (`console_boot.log:232`).

![image](image/5_emulation.png)

- **Baseline** of the earlier boot pass (`emulation_evidence/README_run.md`): `tools/emu/emu_boot_probe.py` answers
  `NoWebDaemon` — the web application `jetkvm_app` is not part of this archive, so there is no HTTP surface and the
  PoC targets the updater directly. (`rk_ota --misc=display` exits with code 2 in this build although it prints the A/B record.)

| Static claim | Dynamic observation | Result |
|---|---|---|
| `rk_ota` writes a package member to the inactive slot without an authenticity check | tampered `system.img` (sha256 differs from the vendor file) → `block_write`, `MD5Check is ok`, `Write … successfully`, rc=0 | confirmed |
| The only check is MD5(source) == MD5(read-back) | `new md5:8b093711b056b3effcfa7dedc44251f3` printed for the partition and for the file | confirmed |
| A/B switch is CRC32 metadata written by the tool | `misc` record rewritten: slot B priority 15, crc `20c0dc9e` | confirmed |
| A modified `system.img` boots and runs attacker code as root | `S19poc` marker, uid=0 | confirmed |
| Scripts in `/userdata/init.d` run as root at boot | `S01poc` marker, uid=0 | confirmed |
| FIT hash / signature handling by the vendor U-Boot | vendor U-Boot and kernel are not executed (QEMU has no RV1106 model) | not verified |
| Download and trigger stage of `jetkvm_app` | application not in the archive | not verified |

## Impact
- Persistent full compromise of the device: attacker-chosen U-Boot, kernel and root file system run with the
  highest privilege on the RV1106 and survive application-level resets. A KVM switch controls keyboard, video and
  USB mass storage of the attached computers, so a compromised device is a direct path into the managed machines.
- All on-device security boundaries collapse for the attacker's image: credentials, cloud/VPN relay tokens, and the
  serial console (`devmode.enable`, unauthenticated `/bin/sh`).
- No rollback protection: an older package takes the same unchecked path, so a fixed device can be downgraded.
- Through the writable `userdata` partition alone (without replacing the system partition) a file-write
  primitive becomes root code execution at the next boot (`/userdata/init.d`, `jetkvm_app.update`).

## Suggested Remediation
1. Sign the package and verify it on the device before anything is written: a detached signature (e.g. RSA-3072
   PSS or Ed25519) over a manifest listing the SHA-256 of every image, checked by `rk_ota` against a public key in
   a write-protected partition; abort on any failure and leave the active slot untouched.
2. Use the FIT signature support already compiled into U-Boot: build the FITs with `mkimage -F -k`
   (`CONFIG_FIT_SIGNATURE`), put the public key into the U-Boot control device tree (`/signature` node), lock the
   boot flow so the signed path cannot be bypassed from the console, and enforce `rollback-index`.
3. Protect the root file system at runtime (dm-verity or an IMA policy) and stop executing unsigned code from the
   writable data partition: remove the `jetkvm_app.update` swap and `/userdata/init.d` sourcing from `RkLunch.sh`
   (or verify those files first), and drop the serial root shell from `/etc/inittab` in release builds.

## Verification notes
- **Re-verified on the real archive (read-only)** with `poc/verify_static.py`, `readelf`, `strings` and
  `llvm-objdump`: members and hashes, FIT nodes, U-Boot control DTB, kernel strings, `rk_ota` imports / strings /
  call graph, and the line numbers of `RkLunch.sh` (29-48, 119-126), `dropbear.sh` (3-9), `/etc/inittab` (24),
  `S20linkmount` (5-16). All agree with the original analysis report and its `verdict.json` (NO_VERIFY).
- **Correction 1 — updater entry point.** The original report lists `rk_ota --tar_path=<path> [--partition=…]
  [--reboot]`. `--tar_path` alone does nothing: `main()` dispatches on `--misc` only and `--tar_path` is read
  exclusively by the `--misc=update` handler at `0x15718`. The working form is
  `rk_ota --misc=update --tar_path=<pkg> …` (a lab run without `--misc` printed only the version banner and exited
  with code 2; that intermediate log was not archived).
- **Clarification — function attribution.** The code at `0x14fd8-0x1506c`, quoted in the original report as the
  "eMMC path", is the common tail of the per-partition updater `0x14e70`, which serves eMMC (`block_write`,
  `0x1427c`) and NAND (`mtd_write`, `0x14168`) alike; the check call is `bl 0x14700` at `0x14fdc`.
- **Additions.** The A/B record uses the Rockchip magic `AB0\0` (not AVB's `nvAB`), lives at offset 2048 of
  `misc`, and its CRC32 (at +28) is not validated on read: the lab record with stored CRC 0 was accepted
  (`flash_misc_before.txt`: `calculate crc32: 818bdcc8`, `local crc32: 0`) and the update proceeded.
- **Minor numeric discrepancy.** The kernel's xz stream starts at `boot.img` offset `0xC021` (`0x9800` + `0x2821`,
  as in `emulation_evidence/vendor.kernel.txt`); the original report states `0xC041`. Immaterial.
- **Unchanged limitations.** `jetkvm_app` (download and trigger stage) is not in the archive and the vendor
  U-Boot/kernel could not be executed in QEMU; these parts remain static-only. The original analysis set
  `keep=false` by policy; the entry was restored (tier `C_restore`) for the Stage 3 persistence paths, of which
  `/userdata/init.d` is now also dynamically confirmed.

## References
- Firmware URL: https://github.com/jetkvm/rv1106-system/releases/download/release/v0.2.8/update_ota.tar
- Firmware ID: B04-27
- Original analysis: `~/FirmwareUpdateAudit/state/batch_04_reports/B04-27/report.md` (verdict `NO_VERIFY`)
- Local evidence: `poc/`, `emulation_evidence/README_run.md` (boot baseline), `emulation_evidence/rk_ota_poc/` (this run)
