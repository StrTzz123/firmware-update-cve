# B05-06 — full-system run of the vendor updater on crafted packages (2026-12-29 04:39–04:40 UTC+8)

This directory is the second emulation record of the report. The first one (parent directory,
00:28–00:36) only booted the stock firmware; this run executes the unmodified vendor updater
`/sbin/up2date` inside the booted vendor system, on two crafted packages, and then cold-boots the
same disk to show the activation stage. Everything was produced by `commands.sh` (an identical copy
of `poc/reproduce.sh`), run once from a clean `_work/repro`; 50 seconds wall clock, exit code 0.

## What ran

| Item | Value |
| --- | --- |
| Sample | official `frm-4-24-7-PearlMini-261110_79698d4-G3.bfrm`, sha256 in `sample.sha256` |
| Guest | vendor bzImage `linux` (4.19.325) with its built-in initramfs, vendor SquashFS rootfs, vendor BusyBox init and services — nothing replaced or patched |
| QEMU | 10.2.1, q35, KVM, `-cpu host`, 2 vCPU, 2048 MiB, igb NIC at 00:13.3/03:00.0, SMBIOS `product=PearlMini` (`qemu.version`, `boot*/qemu.argv`) |
| Disk | `_work/repro/sata.raw`: MBR, partition 1 = 1 GiB ext4 `EPIPHAN_BOOT` holding the 7 stock members, the two crafted packages and the two lab files; partition 2 = 256 MiB, blank (`disk.log`) |
| Kernel command line | `console=ttyS0,115200 loglevel=7 BOOTDEV=/dev/sda1 ROOTDEV=/dev/sda2 panic=5` (the vendor `init.cfg` looks for eMMC `mmc1:0001`, which QEMU does not model) |
| Network | slirp `restrict=on,ipv6=off`; only guest TCP 80 forwarded to an ephemeral `127.0.0.1` port (`boot*/ports.txt`, `boot*/ss-during.txt`, empty `ss-after.txt`) |
| Lab hook | `boot.cfg` is sourced by the stock initramfs `/init` (lines 166–167, a vendor feature). It starts `b05-06-lab.sh` inside the vendor root once the overlay is mounted. The script waits for `/var/run/sysinit.done` and then runs `/sbin/up2date <package>` as root. Vendor files are untouched: `up2date` scripts in the running guest have the same MD5 as in the extracted rootfs (`7255e89e…`, `20a033dc…`). |
| Packages | built by `poc/build_poc.py` (`poc_build.txt`): `b05-06-poc.bfrm` = stock members byte-identical except `bootlogo.ppm` (last byte `0f`→`f0`, MD5 line recomputed in the package manifest) plus an unlisted `up2date.post`; `b05-06-control.bfrm` = small members only, modified `bootlogo.ppm` with the stale (official) MD5 |

## Boot 1 — updater (`boot1/`, `boot1.log`, excerpt `boot1_lab.txt`)

Serial `console.log` line numbers:

| Lines | Observed |
| --- | --- |
| 322–325 | stock `/init` installs the stock image: `Upgrade rootfs (/.boot/rootfs.sfs) found` … `Writing new rootfs to device /dev/sda2: OK` |
| 344–353 | sysinit done at 12.36 s uptime; lab process is `uid=0(root)`; `/boot` is `ro`; `/etc/up2date.d` does not exist |
| 355–369 | **[A] control**: `/sbin/up2date /boot/b05-06-control.bfrm` → `/tmp/update/bootlogo.ppm: FAILED`, `md5sum: WARNING: 1 of 4 computed checksums did NOT match`, `Failed to verify firmware`, exit code **5** |
| 405–428 | **[B] PoC**: `/sbin/up2date /boot/b05-06-poc.bfrm` → all six manifest lines `OK` including the modified `bootlogo.ppm`, `Substituting files. Do NOT interrupt...`, `B05-06-POC up2date.post: running as uid=0(root) gid=0(root) on PLM00050601`, `Update completed successfully. You can reboot the system.`, exit code **0** |
| 429–454 | `/boot` now holds `up2date.post` (629 bytes, root:root 0755), the marker `b05-06-poc-post-ran.txt`, the package manifest and the modified `bootlogo.ppm` (md5 `cafcfd40…`); the uploaded package files were deleted by the updater's own `cleanup` |

`GET /` on the forwarded port: `HTTP/1.1 302 Found` → `/admin/passwords.cgi` (`boot1/http-get-root.txt`).
The VM was terminated with SIGTERM by its own launcher; `qemu exit 0`.

## Boot 2 — activation (`boot2/`, `boot2.log`, excerpt `boot2_lab.txt`)

Cold boot of the same disk. Lines 322–325: the stock `/init` again finds `rootfs.sfs` in `/boot`
(the one the updater staged from the crafted package), writes it to `/dev/sda2` (`OK`) and deletes
it — no check of any kind is performed. The system boots to sysinit (12.89 s) and `GET /` answers
`302` again. Lines 354–381: the first 174,972,928 bytes of `/dev/sda2` hash to `652a11b0…` (the
`rootfs.sfs` of the package), `/boot` contains `up2date.post` and the marker written by the root
payload during boot 1.

## Host-side read-back (`readback.txt`)

`debugfs` on partition 1 after both boots: `up2date.post` 629 bytes uid 0 gid 0 mode 0755,
`b05-06-poc-post-ran.txt` 62 bytes, `md5sum` = the package manifest, `bootlogo.ppm` md5 `cafcfd40…`;
partition 2 first 174,972,928 bytes = sha256 `652a11b0…` = `rootfs.sfs` of the package.

## Limits

- The kernel and rootfs carried by the PoC package are byte-identical to the vendor's (no SquashFS
  was rebuilt); only `bootlogo.ppm` and the added hook differ. "Attacker kernel/rootfs" is therefore
  shown for the staging and activation path, not for a content-modified rootfs.
- The Web upload (`POST /api/system/firmware`), the OTA download and HTTPS were not exercised; the
  updater was invoked directly, which is what both entry points do.
- The standard harness `emu_boot_probe.py` reports `UnsupportedArch` for x86_64 (`emu_boot_probe.log`),
  so the boot was done with a direct `qemu-system-x86_64` command, as in the parent directory.
- Q35 lacks the G3 FPGA/GPIO hardware: `xc3sprog` assertion, `SUSI error`, see parent `hardware.txt`.
