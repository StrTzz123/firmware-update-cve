# Teradek Cube — Firmware signature verification scope is chosen by an unsigned in-image manifest (signature replay → arbitrary firmware install as root)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | Teradek_Cube_firmware_v7.3.14r29337.bin (7.3.14r29337) |
| SHA-256 | 0a23245528ccfd406278b67374177b9c28b806a6ec5e7a069b3381dd8f64849b |
| Vendor | Teradek |
| Firmware ID | B14-04 |
| Report date | 2026-12-28 |

## CVE Submission Summary

Teradek Cube 7.3.14r29337 verifies an RSA-2048/SHA-256 signature over byte streams selected by an unsigned in-image manifest (`signature.lst`), allowing an official signature to be replayed over attacker-arranged content. Both static reproduction and execution of the unmodified vendor updater under QEMU confirmed that a repackaged image passes verification and executes an unsigned installer as root.

- **Affected Product & Firmware:** Teradek Cube, firmware 7.3.14r29337 (`Teradek_Cube_firmware_v7.3.14r29337.bin`); other releases using the same `signature.lst` scheme may also be affected.
- **Vulnerability Type & CWE:** Improper Verification of Cryptographic Signature (CWE-347); CVSS 3.1: 8.8 (`CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/sbin/fw_upgrade` → `upgrade_verify()` / `upgrade_execute()` (`lib/fw_upgrade/upgrade.sh:224-262`) and image `install`.
- **Attack Vector & Preconditions:** Authenticated web firmware upload (any valid web account) or network-path interception of the plaintext HTTP update check (user-triggered); no signing key required.
- **Confirmed Impact:** Immediate root code execution during upgrade and installation/flashing of attacker-controlled kernel, rootfs, and scripts, compromising confidentiality, integrity, and availability.

## Summary

The Teradek Cube 7.3.14r29337 update path does perform an RSA-2048/SHA-256 signature check
(`/sbin/fw_upgrade` → `upgrade_verify`, `lib/fw_upgrade/upgrade.sh:224-246`), and the check is
fail-closed: a missing or invalid signature aborts the upgrade. The flaw is *what* is verified.
The bytes that are hashed are selected by `signature.lst`, a manifest inside the update image that
is itself not covered by the signature and is never compared with the contents of the image.
An attacker can therefore take any official firmware image, keep its genuine `signature.bin` and
its genuine signed byte stream, but replace the manifest and add arbitrary unsigned files
(`install`, `nand-rootfs.tgz`, `nand-kernel.img`, `upgrader.sh`, …). The device reports
"Verified OK" and then installs and flashes the attacker's files as root.

## Vulnerability Details

### Update image and verification

The firmware file is a bare SquashFS 4.0 image (20,344,832 bytes, 17 files). `fw_upgrade`
loop-mounts it at `/tmp/upgrade` (`upgrade.sh:204-222`, `MOUNTPOINT=/tmp/upgrade` at
`upgrade.sh:4`), changes into the mount point and calls the verifier
(`sbin/fw_upgrade:200-211`, public key `fw_key=/etc/fw_key.pem` at `sbin/fw_upgrade:17`;
failure → `ERROR: Firmware not signed!` + `cleanup` + `exit 1`).

`upgrade_verify()` only requires that `signature.bin` and `signature.lst` exist, then runs:

```sh
cat $(cat signature.lst) | openssl dgst -sha256 -signature signature.bin -verify ${key}
```

The verified object is thus the concatenation of the files named in `signature.lst`, in the order
listed. Nothing binds that list to the image: the manifest does not list itself or `signature.bin`,
it is not signed, and the verifier never checks the file set, file count, names or sizes of the
mounted image against it. The official manifest has 15 entries:

```
./checksums  ./cleanup  ./derivative  ./install  ./MGVERSION  ./nand-bootloader.bin
./nand-fstype  ./nand-initrd.img  ./nand-kernel.img  ./nand-rootfs.tgz  ./partitions
./platforms  ./upgrade_files.lst  ./upgrader.sh  ./VERSION
```

Their concatenation is 21,694,487 bytes with SHA-256
`cb5b7b715ff717399794b205f4b86c9e51e5b47aa02e50ba7f2cd0abf282c6ba`.

![image](image/1.png)

### Verified bytes vs. installed bytes

Immediately after verification, `upgrade_execute()` (`upgrade.sh:248-262`) runs `./install`
merely because a file of that name exists in the mounted image. The official `install` (314 lines)
copies **every** file of the image to `/data/upgrade/` (`install:221`,
`UPGRADE_IMG_DIR=$(dirname $0)` at `install:10`, `UPGRADE_FILES_TARGET=/data/upgrade/` at
`install:11`), runs `md5sum -c checksums` (`install:298`, 5 files, with an attacker-supplied
`checksums` file in a crafted image) and sets the EEPROM upgrade flag
(`install:312`, `i2crw /dev/i2c-4 0xa0 0x7f 0x55`).

![image](image/2.png)

In a replay image none of the 15 official file names has to exist as such, so the attacker's own
`install` is executed as root on the live system, and the attacker's own kernel, initrd, rootfs
archive and `upgrader.sh` are what get copied and flashed.

After the reboot the recovery initrd helper `etc/sysconfig/helpers/autoupdate` (155 lines,
byte-identical to the copy in the rootfs) only checks that `/data/upgrade/upgrader.sh` exists and
an attempt counter, then runs it (`autoupdate:134-135`). `upgrader.sh` (507 lines) contains no
`openssl`, `md5sum` or `sha256sum` call at all; it gates only on `CONFIG_UPGRADE_ALLOW`
(`upgrader.sh:464-466`), erases and writes the NAND partitions (`flash_eraseall` / `nandwrite`,
`upgrader.sh:376-394`), extracts `nand-rootfs.tgz` into the rootfs partition
(`upgrader.sh:417`), logs a failed write as "fail, skipping" (`upgrader.sh:390-391`) and still
writes `complete` to the status file (`upgrader.sh:502`).

![image](image/5.png)

### Delivery (attacker model)

* **Authenticated web upload** — `home/www/cgi-bin/upgrade.cgi` (ARM ELF) runs
  `/sbin/fw_upgrade --quiet --http-status --lcd-status %s %s` with
  `--no-setup --any-ver --no-reboot`. Login is required by default
  (`/etc/tdcd.conf`: `TDCD_DISABLE_LOGIN=0`), so any valid web account is sufficient.
* **Remote update check (no device credentials)** — `usr/lib/lua/5.1/fwupgrade.lua:19-21` fetches
  the version metadata from `http://update.teradek.com/json/` over plaintext HTTP;
  `M.read_remote_upgrade()` (`fwupgrade.lua:217-243`) returns the image URL from that JSON and
  `M.upgrade_firmware()` executes `fw_upgrade <options> <url>` (`fwupgrade.lua:339-342`).
  `download()` (`lib/fw_upgrade/utils.sh:27-39`) uses
  `curl --cacert /etc/cacert.pem -s -k -o "${dest}" -L "${url}"`, i.e. TLS verification is
  disabled as well. An attacker on the network path can serve both the JSON and the crafted image;
  a user has to trigger the update check.
* **USB** — `/media/usb/firmware.{txt,json,cfg}` (`fwupgrade.lua:55,181`).

All entry points converge on the same `upgrade_verify`; the defect is the verification scope, not a
missing check on one particular path.

![image](image/4.png)

### Scope and scoring notes

Only version 7.3.14r29337 was analysed; other releases using the same `signature.lst` scheme are
presumably affected. The CVSS vector above scores the authenticated-upload path; the credential-free
MITM path (adjacent network, user triggers the update check) scores 8.0
`CVSS:3.1/AV:A/AC:L/PR:N/UI:R/S:U/C:H/I:H/A:H`. The upload path assumes a valid web account because a
default web password could not be established from the image. The bootloader was not reversed, so
whether it performs a second signature check on the kernel is unknown; this does not affect immediate
root execution via `install`.

## Proof of Concept

Static reproduction on the analysis host (OpenSSL 3.5.5) with the public key extracted from the
firmware's own rootfs (`etc/fw_key.pem`, 2048-bit RSA). No device was used and no network attack
was performed.

1. Unpack the firmware (SquashFS) into a payload directory and `nand-rootfs.tgz` into a rootfs
   directory; take `etc/fw_key.pem` from the rootfs.
2. **t1 — baseline, official layout**: run the device's own command line in the payload directory →
   `Verified OK`.
3. **t2 — attacker re-laid-out image**: concatenate the 15 listed files in manifest order into
   `signed.bin` (21,694,487 bytes, same SHA-256 as above), write `./signed.bin` into
   `signature.lst`, copy the official `signature.bin`, and add any unsigned `install`
   (here a 112-byte marker script) and a junk `nand-rootfs.tgz` (4,096 bytes). The same command
   line returns `Verified OK` (exit 0): the digest and the signature are the genuine vendor ones,
   only the file layout is the attacker's.
4. **t3 — control**: official layout with one listed file (`install`) modified →
   `Verification failure` (exit 1). The RSA signature itself is not forged; the bypass re-uses a
   real vendor signature over a byte stream that the attacker chooses where to place.

![image](image/3.png)

On a device the crafted image is repacked as SquashFS and uploaded (or served through the update
channel). `fw_upgrade` mounts it, `upgrade_verify` passes, `upgrade_execute` runs the attacker's
`install` as root, which copies the attacker's `nand-kernel.img`, `nand-initrd.img`,
`nand-rootfs.tgz` and `upgrader.sh` to `/data/upgrade/` and sets the EEPROM flag; after the reboot
the recovery initrd flashes them.

## Impact

* **Arbitrary firmware installation and persistent root code execution.** The attacker chooses the
  kernel, initrd, rootfs and the scripts that are flashed; the device boots attacker-controlled code.
* **Immediate root code execution** on the running system, because `install` from the image is
  executed as root during the upgrade, independently of the flash stage.
* **Full loss of confidentiality, integrity and availability** of the device (C:H/I:H/A:H),
  including the stored account and OAuth data (`/data/user.hdf`, `/data/oauth`).
* Every official image that uses this scheme can be repackaged the same way; the attacker needs no
  secret, only a public firmware download.

## Suggested Remediation

1. **Sign a canonical manifest and bind it to the image.** The signature must cover a fixed
   manifest (file names, sizes, SHA-256 of each file) that includes every file of the image, or a
   hash of the whole SquashFS image. The verifier must enumerate the mounted image and reject it if
   any file is missing, extra or changed relative to the signed manifest.
2. **Verify the bytes that are actually installed.** Do not hand the verified image over to a
   writable partition (`/data/upgrade`) and flash it after a reboot without re-checking; treat a
   failed `nandwrite` as a failure instead of "fail, skipping".
3. **Protect the update channel.** Serve metadata and images over HTTPS with certificate validation
   (remove `curl -k`) and add anti-rollback (drop the hard-coded `--any-ver` of the web upload).
4. **Hardening.** Remove `--no-sign-check` and the caller-supplied `--key` from production builds.

## Emulation Verification

Dynamic verification used `qemu-arm` 10.2.1 user mode with scripts in `poc/emu/` (see `poc/emu/README.md`) to run the
unmodified vendor updater end to end. The chroot jail is the firmware's own rootfs (`nand-rootfs.tgz`:
`/etc/VERSION` 7.3.14r29337, BusyBox 1.14.2, OpenSSL 1.0.0p, `/etc/fw_key.pem`) with uid 0 (mapped to the
unprivileged analysis user on the host) inside private user, mount, pid, and network namespaces. Vendor executables
are launched through `qemu-arm -L /` (via a static trampoline for child processes), and image mounting bind-mounts
the SHA-256-checked host `unsquashfs` extraction of each image; `/sbin/fw_upgrade`, `lib/fw_upgrade/*.sh`, `openssl`,
and the key are unmodified.

```sh
poc/emu/jail_build.sh _work                       # three images + the jail
timeout -k 5 300 unshare --user --map-root-user --mount --propagation private --pid --fork --kill-child --net \
    bash poc/emu/jail_inner.sh _work/l2/jail <image>      # = poc/emu/jail_run.sh _work <official|attack|tampered>
#   jail_inner.sh: rbind /proc and /dev, tmpfs on /tmp, /data, /var/run, "ready" > /data/upgrade.status
chroot _work/l2/jail /bin/sh /emu/case.sh <image>         # vendor busybox sh, run by qemu-arm -L /; case.sh does:
mount -o loop /emu/images/<image>.bin /emu/chk && cd /emu/chk
cat $(cat signature.lst) | openssl dgst -sha256 -signature signature.bin -verify /etc/fw_key.pem
/sbin/fw_upgrade --quiet --http-status --lcd-status --no-setup --any-ver --no-reboot /emu/images/<image>.bin
```

`/sbin/fw_upgrade` gets the exact option string of the web upload path (`upgrade.cgi`). Images: `official.bin` = the
vendor release file (sha256 `0a232455…849b`); `attack.bin` (sha256
`75ab9e9c550096b7841e022754bca15987bbf404449cb26c343a59683fea6ee7`) = the layout of the PoC above (`signature.lst` =
`./signed.bin`, the genuine `signature.bin`, an unsigned `install` that prints a marker and copies an unsigned
4,096-byte `nand-rootfs.tgz` to `/data/upgrade`); `tampered.bin` (sha256
`91ce60499f0ec0d73b174c4b2f012e3e4b0adbf47a116fea8d2e3dd396831304`) = control: official layout, listed file
`install` modified.

| image | verification command line (`upgrade.sh:233-234`) | vendor `fw_upgrade` | installer | `/data/upgrade.status` |
|---|---|---|---|---|
| `official.bin` | `Verified OK` | proceeds | vendor `install`: md5 checks OK, 17 files staged | `success` |
| `attack.bin` | `Verified OK`; hashed stream = `./signed.bin`, SHA-256 `cb5b7b71…c6ba`, i.e. the official signed stream; `signature.bin` has the official SHA-256 `85a7e420…` | proceeds ("Installing firmware image") | **the unsigned attacker `install` runs as `uid=0(root)`** and stages its unsigned `nand-rootfs.tgz` in `/data/upgrade` | `success` |
| `tampered.bin` | `Verification Failure` | `ERROR: Firmware not signed!` | not executed | `aborted` |

Observed logs for `attack.bin` show `Verifying signature` → `Installing firmware image ...` →
`Executing firmware image`, with the attacker `install` reporting execution as `uid=0(root)` and writing its
unsigned payload to `/data/upgrade`. For `tampered.bin`, the updater reports `Firmware image signature invalid!`,
`ERROR: Firmware not signed!`, and `Upgrade aborted!`.

![image](image/6_emulation.png)

![image](image/7_emulation.png)

* `fw_upgrade` exits with code 1 on every successful `--no-reboot` run, including the official image:
  `upgrade_execute()` sets `error=0` in the same shell, so `[ -z "$error" ]` at `sbin/fw_upgrade:236` is false.
  The web UI reads `/data/upgrade.status`, which was `success` for both `official.bin` and `attack.bin`.
* These results dynamically confirm the core mechanism: `upgrade_verify` accepts an attacker-laid-out image when
  the unsigned `signature.lst` names the genuine signed byte stream, `upgrade_execute` runs the unsigned
  `./install` as root, and the modified-listed-file control confirms that the RSA check itself is intact.

## References

- Firmware URL: https://cdn.teradek.com/Public/Cube/Firmware/Releases/7.3.x/7.3.14/Teradek_Cube_firmware_v7.3.14r29337.bin
- Firmware ID: B14-04
