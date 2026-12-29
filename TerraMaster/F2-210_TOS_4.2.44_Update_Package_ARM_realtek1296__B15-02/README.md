# TerraMaster F2-210 (TOS 4.2.44) — post-unpack installer `install` and `platform.sh` perform no cryptographic signature verification (self-stored SHA-256 trailer only; Web PHP entry handlers partially verified)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494: Download of Code Without Integrity Check (related: CWE-347 Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (conditional on unverified ionCube PHP manual-upload handler; see Summary & Impact) |
| Affected firmware | TOS_A1.0_Update_ARM4.2_4.2.44_LTS23061206_2403260950.bz2 (TOS 4.2.44, ARM64 / Realtek RTD1296) |
| SHA-256 | 3addefe365c72dbc4f67d8845f97db25d373282f925da338a4257ff28a13acbd |
| Vendor | TerraMaster |
| Firmware ID | B15-02 |
| Report date | 2026-12-29 |

## CVE Submission Summary
TerraMaster TOS 4.2.44 for the F2-210 ships an unsigned update archive whose root installer (`install`) and flash validation script (`platform.sh`) perform no cryptographic signature verification, relying only on version/kernel string gates and a self-stored SHA-256 trailer. Dynamic verification in QEMU confirmed that tampered files and a flash image with a recomputed SHA-256 trailer are accepted and installed; end-to-end delivery via the web UI remains conditional on ionCube-encoded PHP upload handlers.

- **Affected Product & Firmware:** TerraMaster F2-210, TOS 4.2.44 (`TOS_A1.0_Update_ARM4.2_4.2.44_LTS23061206_2403260950.bz2`, ARM64 / Realtek RTD1296)
- **Vulnerability Type & CWE:** CWE-494 (Download of Code Without Integrity Check); related CWE-347 (Improper Verification of Cryptographic Signature)
- **Vulnerable Component / Function:** Go installer `install` (`update_tos.go`) and `lib/upgrade/platform.sh` (`platform_hash_verification`, `platform_check_image`, `platform_check_burn_image`)
- **Attack Vector & Preconditions:** Authenticated admin manual upload (`sysbakfunction=3`, CVSS 7.2) or on-path tampering of plain-HTTP JSONP online-update metadata (conditional on ionCube PHP handlers not enforcing an independent trusted hash/signature check)
- **Confirmed Impact:** Arbitrary file write over `/` as root, persistence via `/etc/rc.d/*` init scripts, and acceptance of modified kernel/flash partitions for flashing

## Summary
In TerraMaster TOS 4.2.44, the official update archive (`TOS_A1.0_Update_ARM4.2_4.2.44_...bz2`) carries no digital signature, the device-side Go installer `install` copies every file of an unpacked update tree (`/etc/base/update/`) over `/` as root without signature or manifest verification (linking only `crypto/md5` for local copy integrity), and the flash scripts (`/bin/up.sh` -> `sysupgrade` -> `lib/upgrade/platform.sh`) validate `firmware_*.img` solely against a 32-byte SHA-256 trailer stored inside the image itself.

*Evidence scope (`status: partially_confirmed`):* `install` and `platform.sh` are confirmed both statically and dynamically in QEMU (`aarch64`). However, the preceding Web PHP handlers (`include/ajax/ajaxdata.php` `sysbakfunction=3` manual upload and `sysbakfunction=4/6` online download) are ionCube-encoded and were not decoded or dynamically traversed: the online-update UI (`js/update.js`) fetches release metadata via plain-HTTP JSONP from `time.terra-master.com` but invokes an MD5 check (`sysbakfunction=6`, code `5` = MD5 mismatch) whose expected-digest source is unverified. Accordingly, end-to-end exploitation via admin manual upload (`7.2` `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`) or unauthenticated HTTP JSONP MITM (`7.5` `AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`) remains conditional on those ionCube PHP handlers not enforcing an independent trusted hash/signature check before unpacking into `/etc/base/update/`.

## Vulnerability Details
The package (`.bz2` by name) is an XZ-compressed GNU tar: 7,776 entries owned by uid/gid 0 — 6,126
regular files (`bin/`, `sbin/`, `etc/`, `lib/`, `usr/@appweb/www.bz2`, `tmp/firmware_{1g,2g}.img`),
393 directories and 1,257 symlinks. One of the regular files is the installer `install` (UPX 3.96-packed,
statically linked Go 1.16.3 aarch64 binary built from `/work/qyl/pkgtools/update-tools/update_tos.go`).
The SHA-256 trailers of both flash images were checked statically and match (whole image and each of the
5 partitions).

**1. Installer: no check at all.** `install` runs as root on the unpacked package in `/etc/base/update/`
(wiped at the next boot by `etc/tos/scripts/sysinit:27`). Its only gates are string comparisons:
`uname -r` must equal the kernel release in the package's `boot/.kernel` or `root/.kernel`
(`4.4.18-g8bcbd8a-dirty`) — otherwise it stops with `"Update package is not correct!!!"` — the kernel build number
from `uname -v | awk -F'#| ' '{print $2}'` must equal `kernel_version` (`1235`), the `version` string must
not be older than `low_version` / the installed `/usr/www/version`, and the files in `check_list` must
exist. It then stops services, deletes `remove_list` entries and copies every package entry to the same
path under `/` (`[OK] update <src> -> <dst>`, `[OK] linked <target> -> <link>`, installing symlinks as well as
regular files), stages `tmp/firmware_*.img` to `/tmp/`, creates `/tmp/update.restart` and reboots (it also
expects the run-time directory `/etc/sc.d` to exist). No package hash, manifest or
signature is compared anywhere (no such file exists in the package, and an arbitrarily modified file is
installed, see below); the only digest code in the binary is MD5 (`crypto/md5`, helper
`apputil.Gethashfile`) for its own `[OK]: safe copy` step.

![image](image/5.png)

**2. Flash path: a checksum that travels with the data.** `/bin/up.sh:1-2` sources
`lib/upgrade/platform.sh` and runs `/sbin/sysupgrade -k 1` (see also `sbin/sysupgrade:37,130,185-195`).
`platform_hash_verification` (lines 72-88)
takes the last 32 bytes of the image (or of a partition) as the expected digest and compares them with
the SHA-256 of the bytes in front of it — no key is involved, so anyone can produce a "valid" image.
`platform_check_image` (90-128) applies it to the whole image, also when the image is fetched from an
`http://`/`ftp://` URL (101-105); `platform_check_burn_image` (130-143) re-checks each partition and
writes it with `dd … | mtd write - <label>` (139).

![image](image/1.png)

**3. Entry points, shipped in the same package.** The web UI ships in `usr/@appweb/www.bz2`
(40,513,220 bytes inside the update archive, containing `js/update.js` and
`mod/1.Control/4.SysManage/5.Update.php`). For an online update the admin browser fetches the release metadata with JSONP over
plain HTTP from `time.terra-master.com` and hands the returned package URL to the NAS (lines 21-30);
the NAS then downloads it (`sysbakfunction=4`, line 43-44), and `sysbakfunction=6` (line 75)
returns `5` (vendor UI message: MD5 mismatch) or `7` = start update. A manual upload goes to
`/include/upload.php?targetDir=…` (line 252) followed by `sysbakfunction=3` (line 298). The PHP handlers
(`include/ajax/ajaxdata.php`, `mod/1.Control/4.SysManage/5.Update.php`, …) are ionCube-encoded, so the
server side of these two steps could not be read; everything after them was verified dynamically (see Emulation Verification).

![image](image/2.png)

**4. Same pattern elsewhere.** `etc/tos/scripts/update_initboot` (inside `mnt/bootdev/php7-all.tar`)
downloads a tarball with `wget --no-check-certificate` (line 20/27), compares its MD5 with a value passed
by the caller (30-31) and extracts it into `/` (32). `etc/tos/scripts/diskinit:286-300` is part of the
broader update/disk initialization flow reviewed alongside `update_ui.sh`.

What does exist does not protect the system update: `opkg check_signature 1` (`etc/opkg.conf:5`) with
three usign keys covers application packages only; `etc/tos/scripts/update_ui.sh:7-19` re-checks a copy
with SHA-256 (integrity of the copy, not authenticity); `sysupgrade -F` is an explicit operator option.

## Proof of Concept
Scripts and captured logs are in `poc/` (see `poc/README.md`). No key or secret is needed.
1. Build a tampered package from the genuine one: keep all control files, add
   `etc/init.d/S99b1502poc` (a normal TOS init script whose `start()` writes `/tmp/b1502_pwned.txt`)
   plus its boot link `etc/rc.d/S99b1502poc`, and patch 12 bytes of the kernel partition of
   `tmp/firmware_1g.img`, then recompute the two SHA-256 trailers (`poc/emu/mk_poc.py`).
2. Place the package in `/etc/base/update/` and run the genuine `install` as root.
3. Run the vendor's `platform_check_image` / `platform_do_upgrade` on the patched image.

## Impact
Whenever a modified update archive reaches `/etc/base/update/install`, `install` writes attacker-supplied files and `/etc/rc.d/*` symlinks directly over `/` as `root`, and `platform.sh` accepts a modified `firmware_*.img` whose trailing 32-byte SHA-256 has been recomputed. In the PoC, `mk_poc.py` patched 12 marker bytes `B15-02POC` into the kernel partition to demonstrate `platform_hash_verification` / `platform_do_upgrade` acceptance, and persistence was confirmed by executing the installed `/etc/init.d/S99b1502poc` script via `/etc/rc.common`, which created the marker file.

Because the ionCube-encoded Web PHP handlers (`sysbakfunction=3/4/6`) were not verified, the overall report status is `partially_confirmed`. CVSS is conservatively scored at **7.2** (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`) for the authenticated administrator manual-upload path (`sysbakfunction=3`, given that the official `.bz2` archive contains no signature); if the online-update MD5 check (`sysbakfunction=6`) takes its expected MD5 from the same unencrypted `http://time.terra-master.com` JSONP channel, an unauthenticated on-path attacker with admin confirmation (`UI:R`) would score **7.5** (`CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`).

## Suggested Remediation
1. Sign every update package (and the flash image) with a vendor key held offline (e.g. Ed25519/RSA-PSS
   over a manifest of all package files) and verify the signature against a public key stored on the
   device in `install` *and* in `platform.sh` before any file is written or any partition flashed.
2. Remove the non-cryptographic gates' role as "verification": drop the self-stored SHA-256 trailer as the
   sole check, and make `sysupgrade -F` unavailable from the web update path.
3. Serve update metadata and packages over TLS with certificate validation (no JSONP over HTTP, no
   `--no-check-certificate`), and enable anti-rollback based on the signed version.

## Emulation Verification
**Level 1 — full-system QEMU (aarch64).** The vendor rootfs was booted as an initramfs using the boot recipe
recorded in `emulation_evidence/` (Debian `6.1.0-50-arm64` kernel, 4 virtio modules, vendor `/sbin/init`,
procd and rc.d scripts). The PoC runs from the ramdisk's `/init` and logs to the serial console:

```
qemu-system-aarch64 -name B15-02-poc -no-user-config -nodefaults -machine virt -cpu cortex-a57 -accel tcg \
  -smp 2 -m 2560 -display none -monitor none -serial file:_work/l1/out/console.log -no-reboot \
  -netdev user,id=slirp,restrict=on,ipv6=off -device virtio-net-device,netdev=slirp \
  -kernel _work/l1/k/linux -initrd _work/tos.cpio \
  -append 'console=ttyAMA0,115200 earlycon=pl011,0x9000000 rdinit=/init panic=-1 loglevel=4 init_debug=2'
```
`/lab/poc.sh` (`poc/emu/l1/poc.sh`) waited for the firmware's own readiness flag and nginx, then ran
the vendor code unmodified. Observed on the serial console (`poc/emu/logs/l1_console_poc.txt`, VM up 442 s):
the genuine image and the patched image with a recomputed trailer both pass `platform_hash_verification`
(`rc=0`); the same patch with a stale trailer is rejected by `platform_check_image` (`Invalid image…`, `rc=1`)
while the recomputed one is accepted (`rc=0`) and `platform_do_upgrade` hands all five partitions, including
the patched kernel, to `mtd write` (`rc=0`).

![image](image/3_emulation.png)

The genuine `install`, run on the package, logs `[OK] update /etc/base/update/etc/init.d/S99b1502poc ->
/etc/init.d/S99b1502poc`, the `/etc/rc.d/S99b1502poc` entry and `…/tmp/firmware_1g.img -> /tmp/firmware_1g.img`,
then `install complete!!!` (exit code 0). Afterwards both files hold the attacker's bytes (sha256 `80c6f528…`,
`6c40deea…` = the patched image), `/etc/rc.common /etc/init.d/S99b1502poc start` creates `/tmp/b1502_pwned.txt`,
`/tmp/update.restart` exists and the staged image passes the vendor pre-flash check.

![image](image/4_emulation.png)

**Level 2 — qemu-user component emulation.** The same installer, platform.sh and busybox (aarch64) were
also run under `qemu-aarch64` inside a bubblewrap jail whose `/` is a private copy of the rootfs
(`poc/emu/l2_setup.sh`, `l2_run.py`): `platform_hash_verification` returned 0 for the genuine image and
for the patched image with recomputed trailer, 1 for the same patch with a stale trailer, at both the
whole-image and the kernel-partition granularity (`poc/emu/logs/l2_hash.txt`); `install` printed the same
lines as in the VM and `install complete!!!` (`poc/emu/logs/l2_install.txt`), after which the planted
script, the `/etc/rc.d/S99b1502poc` link and `/tmp/update.restart` were present and its `start()` wrote the
marker (`l2_after.txt`). While it ran, `/proc/<pid>/mem` of the qemu process was read to dump the
UPX-unpacked installer (`image/5.png`).

| Claim (static) | Dynamic result |
|---|---|
| Checksum trailer only, no key (`platform.sh:72-88`) | patched kernel image with recomputed trailer: `platform_check_image` → `rc=0`, `platform_do_upgrade` → `rc=0`; the patched kernel partition is passed to `mtd write - kernel` |
| The check is active, not broken | same patch with stale trailer: `Invalid image. Contents do not match checksum`, `rc=1` |
| Installer copies without verification | `[OK] update /etc/base/update/etc/init.d/S99b1502poc -> /etc/init.d/S99b1502poc`, `install complete!!!`; file present afterwards with the attacker's content (sha256 `80c6f528…`) |
| Persistence | `/etc/rc.d/S99b1502poc` installed by the package; `/etc/rc.common /etc/init.d/S99b1502poc start` creates `/tmp/b1502_pwned.txt` |
| No crypto package in `install` | only `crypto/md5` linked (dump of the unpacked binary) |

Test harness configuration: `uname` returns the vendor kernel identity strings from the package so the
installer's kernel-release gate is exercised; `/proc/mtd` exposes the board's 7-partition table and `mtd`
records the submitted image bytes for inspection; `reboot` is intercepted to keep the test environment
running; and the TOS run-time directory `/etc/sc.d` is present. In the VM the `rc.d` entry is a regular
file copy, while in the Level 2 jail symlinks are preserved and `install` re-created the link itself
(`[OK] linked ../init.d/S99b1502poc -> /etc/rc.d/S99b1502poc`).

## References
- Firmware URL: https://download3.terra-master.com/TOS%20packages/TOS%20update%20packages/4.2/realtek1296/TOS_A1.0_Update_ARM4.2_4.2.44_LTS23061206_2403260950.bz2
- Firmware ID: B15-02
- Boot record used for the VM: `emulation_evidence/README_run.md`
