# WTI Console Server (TSM) v8.13 — firmware update has no signature verification: a self-referential MD5 trailer lets an attacker install arbitrary firmware

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); aggravating: CWE-295 (ZTP firmware download with `curl -k`), CWE-693 (version lock switched off by a field of the uploaded file) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` (network delivery: on-path attacker against the device's firmware download, see Impact); 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` if only the authenticated CLI/REST upload is counted |
| Affected firmware | `uimage_3352_128512_tsm_v8.13.img` (Console Server / TSM firmware v8.13, uImage name `wti3352_tsm`, ARM EABI5) |
| SHA-256 | a595facd5af7a83f017f95adb1f698728341c22a470a861fa641308503fa4e5b |
| Vendor | WTI (Western Telematic, Inc.) |
| Firmware ID | B09-01 |
| Report date | 2026-12-29 |

## CVE Submission Summary

WTI Console Server (TSM) v8.13 performs no cryptographic signature verification on firmware updates: `/bin/brmd5` only compares an MD5 digest stored inside the uploaded file against a hash of that same file, allowing anyone who supplies an image to forge a matching digest. Once accepted, `bin/server` schedules `/etc/firm.sh` via cron to flash the image as root, resulting in arbitrary persistent firmware installation.

- **Affected Product & Firmware:** WTI Console Server (TSM) v8.13 — `uimage_3352_128512_tsm_v8.13.img` (SHA-256 `a595facd5af7a83f017f95adb1f698728341c22a470a861fa641308503fa4e5b`).
- **Vulnerability Type & CWE:** Improper Verification of Cryptographic Signature (CWE-347); aggravating CWE-295 (`curl -k` in ZTP downloads) and CWE-693 (version lock disabled by an uploaded-file field). CVSS 3.1: 8.1 (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/bin/brmd5` (`checker()` @0x8c9c) and `bin/server` (`DoFirmwareUpgrade()` @0x1439b4, `Writefirmdotsh()` @0x327464), flashed by cron-executed `/etc/firm.sh`.
- **Attack Vector & Preconditions:** Network delivery via on-path tampering of ZTP/DHCP or scheduled upgrades (`curl -k`, no TLS validation), file substitution during an open upgrade session (TFTP/FTP into `/tmp/ramdisk1`), or authenticated CLI/REST upload; a recomputed trailer MD5 and matching unit-type string pass all checks, and `vX.XX***********` bypasses the version lock.
- **Confirmed Impact:** Arbitrary persistent firmware flashing as root, enabling full compromise of console sessions and credentials. Dynamic testing of the unmodified vendor `brmd5` in the booted vendor rootfs confirmed acceptance (exit 0, `/tmp/parseOK.txt`) of a rootfs-modified image with a recomputed digest.

## Summary

The firmware update chain of the WTI Console Server (TSM) v8.13 never verifies a signature or any
vendor secret. Every full-image update path (CLI menu upload over FTP/SFTP/TFTP, REST/Web API,
ZTP/DHCP auto-upgrade, scheduled upgrade) ends in the same three steps: `/bin/brmd5` is run on the
uploaded or downloaded file, the file is moved to `/tmp/ramdisk1/image.binary1`, and `bin/server`
writes `/etc/firm.sh`, which cron executes as root every minute to erase the NAND/NOR partitions and
copy the file into them, followed by a reboot. The only check performed by `brmd5` is an MD5 that is stored
**inside the uploaded file itself** (plus a `grep -F` of a model string that is also taken from the
file). An attacker who can supply the file can therefore recompute the digest for arbitrary content.
Running the unmodified vendor `brmd5` inside the booted vendor rootfs confirmed that a firmware image
with a modified rootfs and recomputed trailer digest is accepted (`/tmp/parseOK.txt`, exit code 0)
exactly like the vendor original, and passes the `firm.sh` pre-flash check.

## Vulnerability Details

**Distribution file layout** (39,816,411 bytes). A U-Boot legacy multi-file uImage (zImage, 256 MiB
ext2 ramdisk, DTB) is followed by a 112-byte trailer of seven 16-byte records:

| offset | bytes | meaning for `brmd5` |
|---|---|---|
| 0x25f8c6b | `UARTINTEL*******` `VERSIONLOCK*2309` `v8.13***********` `FLASHW5R0*******` `FLASH8BIT*******` | text records read by the version / model checks |
| +80 | 16 bytes `459a7b00c90a69e0e964d5af0dbe3620` | the "expected" MD5 |
| +96 | `TSM***********1A` | unit-type line, copied to `/tmp/unittypeextract.txt` |

`brmd5` (13,904 bytes, links only `libc.so.6`) cuts the last 32 bytes off the file and hashes the
remaining bytes with a built-in MD5; the result is compared with the 16 bytes that were just read
**from the same file** (`checker()` @0x8c9c: `read(fd, 0x13084, 16)` @0x8e90, compare loop
0x917c-0x91a0). There is no key, no nonce and no trusted reference value.

![image](image/1.png)

The vendor file itself satisfies `MD5(file[:-32]) == file[-32:-16]`, which is exactly what an
attacker reproduces for a modified image:

![image](image/2.png)

**What happens after `brmd5` returns 0.** `bin/server` (4,517,932 bytes) calls
`system("/bin/brmd5 /tmp/ramdisk1/name.binary")` in `DoFirmwareUpgrade()` @0x1439b4 (call @0x146678,
abort on non-zero @0x146680), then `system("mv /tmp/ramdisk1/name.binary /tmp/ramdisk1/image.binary1")`
(@0x146708) and `Writefirmdotsh()` @0x327464. `etc/crontab:11` runs the generated script as root
every minute. Its only content check is `grep -F "$varname" /tmp/unittypeextract.txt` — a substring
match against the unit-type line that the uploaded file carried — after which it erases `/dev/mtd0`,
copies the file to it, `nandwrite`s it to `/dev/mtd8`, changes the U-Boot boot command and reboots:

![image](image/3.png)

**Secondary weaknesses (same code path).**
* *Version lock is attacker-controlled.* `checker()` compares the trailer's version record with
  `/etc/WTI.unit` (factory value `TSM Version 6.59`, rewritten at boot to `TSM Version 8.13` plus
  `FLASH8BIT`/`UARTINTEL` lines); a record of `vX.XX***********` sets the bypass flag
  @0x9080-0x9098 (`strcmp` @0x9088, flag set @0x9094; as does a local `/tmp/versionBYPASS.txt`,
  `main()` @0x8774, and the `versionbypasslocal` field of the tar/XML variant @0x93f8). Older or
  differently-versioned firmware is therefore accepted.
* *Unauthenticated network delivery.* The ZTP / DHCP auto-upgrade downloads the image with
  `curl %s --output /tmp/ramdisk1/name.binary --verbose --retry 5 --retry-delay 5 --connect-timeout 30 -s -f -k`
  (string @file offset 0x444404 / vaddr 0x44c404, referenced @0x33895c, `system()` @0x3389f4), i.e.
  without TLS certificate validation, and then runs the same `brmd5` → `mv` → `Writefirmdotsh()`
  sequence (@0x338af0, 0x338b54, 0x338c58). During a CLI upgrade the device also starts an xinetd
  TFTP service `user = root`, `server_args = -c <dir>` (template in `bin/wtinwcon` @ file offset
  0x85c8c) and vsftpd with `local_root=/tmp/ramdisk1`, `write_enable=YES`, `guest_username=root`
  (`etc/vsftpd_4.conf`).
* *Incremental packages* (a tar containing `install.xml`) branch from `firm.sh` to
  `/bin/wtinwcon incrementalupgrade`; `bin/server` holds the matching `cp -af /tmp/%s /%s%s` and
  `chmod 0744 /flash2/updates/precopy.sh` strings (file offsets 0x42e310, 0x42e3fc). This branch is
  likewise not protected by any cryptographic signature.

## Proof of Concept

`poc/forge_md5_image.py` (standard library only) builds an image that differs from the vendor release
in its rootfs: inside the ext2 ramdisk the cron job `*/5 * * * * root /bin/wtinwcon testpipe` is
replaced, same length and in place, by `* * * * * root touch /tmp/FORGED_FW; :` — once flashed, the
device would execute an attacker command as root every minute. The ramdisk is gzipped again, the
uImage CRCs are recomputed, and the 112-byte trailer is appended with **our own** MD5.

```sh
python3 -I poc/unpack_uimage.py uimage_3352_128512_tsm_v8.13.img _work/unpack   # split + gunzip
debugfs -R "rdump / _work/unpack/rootfs" _work/unpack/ramdisk                    # read-only extraction
debugfs -R "blocks /etc/crontab" _work/unpack/ramdisk                            # -> (0):197551
python3 -I poc/forge_md5_image.py uimage_3352_128512_tsm_v8.13.img _work/forge _work/unpack/rootfs/etc/crontab 197551
```

| file | trailer MD5 field | expected `brmd5` result |
|---|---|---|
| `forged.bin` (39,801,360 B, sha256 0fe6b1b1…08facb) | recomputed by the attacker (`a28bd575…`) | accepted |
| `tampered_stale_digest.bin` (same payload, vendor digest left in place) | vendor's `459a7b00…` | rejected |
| `forged_v6.00.bin` / `forged_vX.XX.bin` (same payload, other version record) | recomputed | lock probe |

`poc/disannotate.py` produces the annotated disassembly used in the screenshots and
`poc/make_shots.py` re-renders them. The complete emulation run is `bash poc/emu/run_poc.sh <report_dir>`.

## Impact

An attacker who can get a file into the update channel installs arbitrary firmware with full, persistent
control of the console server: all configured serial-console/telnet/SSH sessions and credentials that pass
through it can be captured or altered, and the device becomes a foothold on the management network.
Delivery does not require the admin password when the device fetches its firmware over the network
(ZTP/DHCP auto-upgrade or scheduled upgrade: an on-path attacker substitutes the file because `curl`
runs with `-k`; AC:H because this needs the auto-upgrade feature to be in use), or while an upgrade
session is open (TFTP/FTP upload into `/tmp/ramdisk1`). A holder of the CLI/REST credentials can
additionally flash older firmware because the version lock is disabled by a field of the file itself.

## Suggested Remediation

1. Sign the firmware image (e.g. RSA/ECDSA over a hash of the whole image, U-Boot FIT with verified
   boot or an equivalent in `brmd5`/`server`) and verify it against a public key stored in the device
   before anything is written to flash; remove the self-referential MD5 as an authorisation check.
2. Validate TLS server certificates for ZTP and scheduled downloads (remove `-k`, keep the CA bundle)
   and fetch over HTTPS only; require an authenticated transfer for CLI uploads.
3. Keep the anti-downgrade version lock under device control (not in the uploaded file or `/tmp`).

## Emulation Verification

* **Full-system QEMU 10.2.1** (`qemu-system-arm -M virt -cpu cortex-a15 -m 1024M -smp 2 -accel tcg`,
  booting Debian `vmlinuz-6.1.0-50-armmp` with the vendor rootfs).
  The vendor rootfs (debugfs `rdump` of the ramdisk component, preserving owners and modes from the
  ext2 listing) is packed as an initramfs; an init script mounts the virtual file systems, loads the
  virtio modules and `exec`s the **unmodified vendor `/sbin/init`**. The vendor scripts bring the system
  to run level 3 and start `/bin/server` (pid 860). A test script then runs as root on the virtio console
  and executes the vendor `brmd5` on the test files placed in `/tmp/ramdisk1`, exactly as `bin/server` does.
  Command: `bash poc/emu/run_poc.sh <report_dir>` (unpack → forge → build initramfs → boot; VM time 116 s;
  `qemu.cmd`, serial and console logs in `emulation_evidence/report_run_2026-12-29/`).
* **Observed** (guest output; `/bin/brmd5` in the VM has the same md5 `e62421b9…` as the file in the image):

| test | `/bin/brmd5 /tmp/ramdisk1/name.binary` | flag file |
|---|---|---|
| 1 vendor file (control) | exit code 0 | `/tmp/parseOK.txt` |
| 2 modified payload, vendor digest left in place | exit code 1 | `/tmp/parseFAIL.txt` |
| 3 **forged payload, recomputed digest** | **exit code 0** | **`/tmp/parseOK.txt`** |
| 4 forged payload, version record `v6.00` | exit code 93 (`checker()` returns -93, `main()` its absolute value) | `/tmp/parseFAIL.txt` |
| 5 forged payload, version record `vX.XX` | exit code 0 | `/tmp/parseOK.txt` |

![image](image/4_emulation.png)

Replaying the next steps of `bin/server` on the accepted forged file — `mv` to
`/tmp/ramdisk1/image.binary1` (39,801,328 bytes after the 32-byte cut) and the `DOUBLECHECK` block of
the generated `firm.sh` — also passes (`DOUBLECHECK=BINGO`, exit 0), matching the pre-flash checks that
precede `eraseall /dev/mtd0` / `nandwrite /dev/mtd8`:

![image](image/5_emulation.png)

* **Static vs. dynamic:** self-referential MD5 (0x8e88 / 0x917c-0x91a0) — confirmed (tests 2/3); 32-byte
  truncation — confirmed (file size after `brmd5`); `vX.XX` lock bypass (0x9080) — confirmed (tests 4/5);
  `firm.sh` substring check — confirmed in the VM with the script text taken from `Writefirmdotsh()`.

## References

- Firmware URL: https://ftp.wti.com/pub/TechSupport/Firmware_ARM/Console/v8.13/uimage_3352_128512_tsm_v8.13.md5
- Firmware ID: B09-01
- PoC and evidence: `poc/` (forge tool, annotated disassembly, emulation scripts), `emulation_evidence/report_run_2026-12-29/`
