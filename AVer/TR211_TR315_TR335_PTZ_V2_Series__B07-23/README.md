# AVer TR211 / TR315 / TR335 / PTZ V2 — firmware update has no signature verification: a hardcoded 7-Zip password and plaintext MD5 digests are the only checks

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-321 (Use of Hard-coded Cryptographic Key), CWE-798 (Use of Hard-coded Credentials) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `TR211+TR315+(N)+TR335+(N)+PTZV2+series+Firmware+v0.0.0000.78+and+release+note.zip` (0.0.0000.78, flasher build "Aug 4 2026 8.4.0") |
| SHA-256 | `7526852a47673d162ed5c3ad81753f07cc054c38ea2de5bf3d0bb8ad255737f6` |
| Vendor | AVer Information Inc. |
| Firmware ID | B07-23 |
| Report date | 2026-12-29 |

## Summary

The update package of AVer's TR211/TR315/TR335/PTZ V2 cameras (Novatek NT98530, aarch64) is an
unsigned tar whose partition images are merely **7-Zip-AES encrypted with a static password that is
embedded in the flasher shipped inside the same public package**. The flasher (`thanos`, run as root
by the web `system` FastCGI / `ladon`) decrypts every image with that password, writes it raw to the
eMMC A/B partitions and only compares an **unkeyed MD5 that travels in plaintext next to the image**.
No RSA/ECDSA signature, certificate or trusted root exists anywhere in the chain. Anyone who can
reach the web upload (HTTP Basic, factory credential `admin:admin` is part of the image) or the
USB/NDI update channel can therefore build a package that is accepted in full — verified in QEMU
with an attacker-modified `appfs` partition (`/aver/go.sh`) that was decrypted, flashed to the
inactive eMMC slot (`/dev/mmcblk2p6`), verified by MD5, and selected in `/mnt/var/partition.cfg` for
the next boot.

## Vulnerability Details

**Package layout.** ZIP → `0.0.0000.78.dat` (POSIX tar) → `update/ISP/Bin/{thanos,7za,reboot,…}`,
`update/ISP/Kernel/{fdt,atf,uboot,kernel,ramdisk,rootfs,appfs}.dat` (7-Zip, `AES-256 Deflate/Store`)
and, in plaintext, one `<name>.md5` / `<name>.full.md5` / `<name>.full.size` per image.

**1. The only secret is a hardcoded symmetric password.** `thanos` derives the 7-Zip password at
run time from its own `.data`: 16 bytes at `0x41a1b0` XOR `0x22` give the AES-128 key
`v003003--wecan#1`; `AES_decrypt` (ECB) of the 16 bytes at `0x41a1c0`
(`3f3be8505bb05146ae6ac4376bd79655`) yields `AVer3669` (PKCS#7 `08` padding, zeroed at `0x4028e0`).
The password is then passed on a command line to the bundled 7-Zip:
`7za x <image>.dat -pAVer3669 -o<dir>` (`0x4024a0`, `0x402050`). Because the flasher is distributed
in the public update, the "encryption" is obfuscation, not authorisation.

![image](image/1_thanos_hardcoded_password.png)

**2. Integrity = unkeyed MD5 taken from the same package.** `compare_integrity@0x401758` reads the
32-char `<name>.md5` shipped beside the image, mmaps the freshly written partition and calls
OpenSSL `MD5()` + `strcmp`. `thanos` imports only `MD5`, `AES_decrypt` and `AES_set_decrypt_key` —
no `RSA*`/`EVP_*`/`*verify*` symbol exists. An attacker who edits an image simply recomputes the
digest. `thanos` also copies the archive's own `7za` to `/usr/bin` (RW overlay partition) when none
is installed, and performs no version / anti-rollback comparison.

![image](image/2_thanos_md5_only_gate.png)

**3. Entry point.** `lighttpd` protects `/` with HTTP Basic (`conf.d/auth.conf`) against
`/etc/lighttpd/plain.pwd`, which ships as `admin:admin`. `POST /system/` is served by the FastCGI
program `/mnt/app/webui/system`, started by `/mnt/app/aver/go.sh:219` with `spawn-fcgi … -F 1 -M 0777`
and no `-u`, i.e. as root. `main@0x401cb8` writes the request body to `/mnt/sky/isp.tar`
(`FCGI_fopen` at `0x401ffc`), runs `rm -rf /mnt/update` (`0x402454`) and
`tar -C /mnt/update -xvf /mnt/sky/isp.tar` (`0x4024a8`) and then either signals `ladon`
(`isp_file_ready` on `/tmp/update_fifo_S2L`, which runs `/mnt/update/update/ISP/Bin/thanos go&`)
or runs `/mnt/misc/update/ISP/Bin/thanos go&` itself (`0x402518`). The CGI performs no check at all.

![image](image/3_web_entry_system_fcgi.png)

**4. What gets written** (`doisp@0x4026a0`, confirmed by the emulation below). The active slot is
read from `/mnt/var/partition.cfg` (`aver-boot-part:1|2`); the *other* slot is written: `fdt` →
`/dev/mmcblk2p8`, `kernel` → `p14`/`p13`, `ramdisk` → `p4`/`p1`, RW rootfs (ext4, Android sparse via
`simg2img`) → `p5`/`p2`, `appfs` (`/mnt/app`) → `p6`/`p3`. Raw images are written with
`cat <image> > /dev/mmcblk2pN` *before* the MD5 is computed; on success the slot is switched with
`shred -zuf /mnt/var/partition.cfg; echo -n aver-boot-part:<other> > /mnt/var/partition.cfg`.

## Proof of Concept

All commands run on the server against a read-only copy of the firmware (scripts and logs in `poc/`).

1. Recover the password from the flasher (`poc/keycheck.py`) — `7z t -pAVer3669` then passes for all
   seven shipped containers and every decrypted image matches its plaintext `.md5`
   (`poc/verify_vendor_package.txt`):

```
thanos .data @0x41a1c0 (ciphertext) : 3f3be8505bb05146ae6ac4376bd79655
AES-128-ECB decrypt (raw 16 bytes)  : 41566572333636390808080808080808   ("AVer3669" + 0x08 padding)
=> password (C string at .bss 0x41a238): 'AVer3669'
appfs.dat                      Everything is Ok
appfs.ext4.emmc.bin.raw        92f1721f157f6501206cb21b9932c47e  92f1721f157f6501206cb21b9932c47e  MATCH
```

2. Forge a partition. `poc/forge_appfs.sh` decrypts `appfs.dat`, adds two lines to the vendor boot
   script `/mnt/app/aver/go.sh` (executed as root by `/etc/init.d/S48ladon.sh` at every boot):
   `echo "POC-BACKDOOR ran as uid=$(id -u) …" > /mnt/var/poc_backdoor.log` (`poc/emu/go_sh.diff`),
   re-encodes the ext4 image as Android sparse, packs it with the same 7-Zip method and password,
   writes the new `appfs.md5` / `appfs.full.md5`, and rebuilds the tar (`poc/emu/forged_package.sha256`,
   forged `appfs.full.md5 = b1b0a9bfc95d56805109135d164d2fb3`). Nothing else is changed.
3. Deliver it as the device does: unpack the tar to `/mnt/update` and run the unmodified
   `update/ISP/Bin/thanos go` — see the emulation below.

## Emulation Verification

- **Level:** full-system QEMU — `qemu-system-aarch64 10.2.1 -M virt -cpu cortex-a57 -accel tcg -smp 2
  -m 2048 -kernel $W/Image -initrd $W/lab.cpio.gz -append "console=ttyAMA0,115200 rdinit=/lab/init
  panic=-1 loglevel=4" … -no-reboot` (`poc/emu/qemu.cmd`). The initramfs is the vendor `ramdisk.dat`
  cpio (busybox 1.31.1, glibc 2.30) plus the vendor `/usr/bin`, `/usr/lib` taken from the RW ext4
  partition, i.e. the shipped userland; the kernel is a generic arm64 Linux 6.8 (the Novatek kernel
  does not start on `virt`).
- **Stand-ins (no camera hardware in QEMU):** `/dev/mmcblk2pN` are plain files, the two MCU UARTs are
  a spare pl011 port and a virtual console, `LD_LIBRARY_PATH` is set as in vendor `/etc/profile`.
  `thanos`, `7za`, `simg2img`, busybox and libcrypto are the **unmodified vendor binaries**; the
  password is derived by `thanos` itself at run time. The HTTP upload itself was not replayed: the
  lab ran exactly the command the `system` FastCGI runs (`tar -C /mnt/update -xvf <package>`) and
  then `thanos go`, as `ladon` / the CGI do.
- **Observed (forged package):** `7za x …/appfs.dat -pAVer3669 -o/mnt/sky` → `SUCCESS`,
  `simg2img … /dev/mmcblk2p6` → `SUCCESS`, `compare_integrity 225, md5_build=b1b0a9bf…, result=b1b0a9bf…
  size=201326592`, `update_ext4_partition: 476 md5 /dev/mmcblk2p6 ok`, `[nvt] isp done`,
  `echo -n aver-boot-part:2 > /mnt/var/partition.cfg` — the attacker partition is written and the
  boot slot is flipped. The other four images (vendor, unmodified) passed as well
  (`md5 /dev/mmcblk2p8|p14|p4|p5 ok`).

![image](image/4_emulation_forged_update.png)

- **Observed (negative control, same VM):** the same package with one digest *not* recomputed
  (`fdt.md5` left at another value) is rejected at the first partition —
  `compare_integrity … md5_build=24aa0bf6…` vs `result=cfd7a129…`, `md5 /dev/mmcblk2p8 fail`,
  `[nvt] isp error`, `/mnt/var/partition.cfg` unchanged. Afterwards the forged script is found in
  the flashed partition (2 marker lines at ext4 block 24966, 0 at the vendor file's old block).

![image](image/5_emulation_control_result.png)

| Static finding | Dynamic result |
|---|---|
| Password derived in `thanos` from `.data`, passed as `-p…` to 7za | confirmed — log shows `-pAVer3669` |
| Only an unkeyed MD5 from the package gates the write | confirmed — recomputed MD5 accepted, stale MD5 rejected |
| `appfs` written to the inactive slot and slot switched on success | confirmed — `md5 /dev/mmcblk2p6 ok` → `aver-boot-part:2` |
| Web CGI uploads and untars without checks | code/config only (lighttpd + FastCGI not booted) |
| `which 7za` fallback copies the archive's 7za into `/usr/bin` | not exercised (shipped image already has `/usr/bin/7za`) |

The full serial log is `poc/emu/console.log`. The earlier `emulation_evidence/` run of the previous
pass had no password and could only list the archives from a generic VM (`emu_boot_probe.py`:
`UnsupportedArch`); it is superseded by this run.

## Impact

An authenticated administrator reaching the web interface (`lighttpd` requires `valid-user` for `/`,
and `/etc/lighttpd/plain.pwd` ships with `admin:admin`), or an attacker with access to the USB-CDC /
NDI update channel, can flash modified partition images to the inactive A/B slot and switch
`/mnt/var/partition.cfg` so the modified slot is selected on the next reboot:
backdoored boot scripts, kernel or initramfs, persistent access to video/audio, and a stepping stone
into the camera's network. A modified image is indistinguishable from a genuine vendor update, and
older releases can be re-installed (no anti-rollback). Whether Novatek secure boot (RSA code is
present in `u-boot`) is blown into eFuse on shipped units could not be determined from the image.

CVSS: The primary score `7.2` (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`) models
administrator-authenticated web upload, because `/etc/lighttpd/plain.pwd` in the firmware defines
only `admin` and no lower-privileged web account role was verified. If non-admin web accounts exist
and `valid-user` allows them to invoke `POST /system/`, the conditional score is `8.8`
(`CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`). Authenticating with the factory default
`admin:admin` still requires administrator credentials (`PR:H`; the default credential itself is a
separate CWE-798 exposure).

## Suggested Remediation

1. Sign every partition image (or the package manifest) with an online-verification key whose public
   part lives in the boot chain, and verify the signature in `thanos` **before** writing any
   partition and again in the bootloader before booting a slot; cover `/mnt/var/partition.cfg` with
   an anti-rollback counter.
2. Stop relying on the embedded 7-Zip password and on MD5 files from the package; remove the
   hardcoded key material (`AVer3669` / `v003003--wecan#1`) from shipped binaries.
3. Force a password change at first login / on first network access, and run the `system` FastCGI
   (and the `thanos` copy of `7za`) as an unprivileged user with a minimal writable surface.

## References

- Firmware URL: https://communication.aver.com/DownloadFile.aspx?n=6031%7C117649E2-B69A-4D1B-AD0D-F4247338487D&t=ServiceDownload
- Firmware ID: B07-23 (analysis: `state/batch_07_reports/B07-23/`)

## Verification notes

Re-verified against the real files (read-only, unpacked with 7z/tar, `liblzo2` for the lzop
initramfs and an Android-sparse → raw converter for the ext4 images, `debugfs` for single files):
the `.data` bytes, key, ciphertext and password; all nine MD5 values (`*.md5` = MD5 of the decrypted
file, `*.full.md5` = MD5 of the expanded ext4 image); the `thanos` disassembly at every quoted
address (`llvm-objdump`); `plain.pwd`, `auth.conf`, `go.sh:219`; the `system` FastCGI flow. All of it
matches the original analysis with these corrections/precision notes: (1) the original report says a
forged package can carry `uboot`/`ATF` — in this flasher build `thanos` never extracts `atf.dat` or
`uboot.dat` (no such string in `thanos` or `ladon`; only stale `atf.bin`/`u-boot.bin` are deleted by
`clear_storage`); five partitions are written, as the emulation log shows. (2) Exact call sites:
`FCGI_fopen` at `0x401ffc`, `system(rm -rf …)` at `0x402454`, `system(tar …)` at `0x4024a8`.
(3) The `.md5` files must be 32 characters without a newline — a first forged package whose digest
file ended in `\n` was correctly rejected by the flasher (`poc/emu/console_newline_md5_rejected.log`).
