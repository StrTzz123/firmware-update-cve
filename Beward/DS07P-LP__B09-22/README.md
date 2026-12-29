# Beward DS07P-LP — Firmware update packages (`.udx`) are applied without any signature or digest verification

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (the upload CGI requires Administrator credentials; a device in its factory-default state has `admin`/`admin`) |
| Affected firmware | `DS07P-LP_3.1.0.0.4.27.zip` (Beward DS07P-LP SIP door station; firmware 3.1.0.0.4.27, web UI 2.1.3.8, daemon build Jul 21 2023) |
| SHA-256 | `6fcea97039f03a41f3d4b1b8ff8ef84f53f7acf7e2c193bd0dbf0aebadc891fb` |
| Vendor | Beward |
| Firmware ID | B09-22 |
| Report date | 2026-12-29 |

## Summary

Firmware for the Beward DS07P-LP is distributed as vendor-specific `.udx` archives that are uploaded to the device
(`POST /cgi-bin/upgrade_cgi`). The device-side updater (`SS_NETMAIN_UpdateFile` in the main daemon `/usr/ix3000`)
only compares four magic words, the record count and the declared length, plus a few compatibility bytes that are
copied from the archive header itself; there is no signature, hash or CRC anywhere in the update chain. Every record
of the archive is then applied as instructed by its own directory entry: a record named `run_once.sh` is executed by
`system()` as root, any other record is written verbatim to the absolute path it names, `uImage`/`rootfs.part`
records are flashed raw to `/dev/mtd1`. An attacker who can reach the upload endpoint with Administrator credentials
(HTTP Digest; factory default `admin`/`admin`), or who can tamper with a package fetched over the plaintext FTP/TFTP
import, therefore gets arbitrary code execution as root and a persistent firmware implant. A forged 1,515-byte
package built without any key was accepted by the unmodified vendor daemon in full-system QEMU and its
`run_once.sh` record ran with uid 0.

## Vulnerability Details

**Where.** All update logic lives in `/usr/ix3000` (stripped ARM EABI5 ELF, sha256 `58d5906a…89469`, shipped as
`/usr/ix3000.tar` inside `part1.udx`). Entry points (static analysis): web upload `POST /cgi-bin/upgrade_cgi`
(handler at VA 0x4a1ec, file type 0x10 = `.udx`; `web/en/sysupgrade.asp` posts part1 → part2 → part3), the remote
import `GET /webs/upgrade_cgi?filename=…` over FTP/TFTP (`sysupgrade.asp:186`), ONVIF
`__tds__UpgradeSystemFirmware` / `__tds__StartFirmwareUpgrade`, a second upload CGI (VA 0x55600) and the boot-time
kernel flash of `/usr/kernel.img`. They all end in `SS_NETMAIN_UpdateFile` (VA 0x69308). Only the web upload was
exercised dynamically (see Emulation Verification).

**Container.** `.udx` = 64-byte header, a directory of 256-byte records, the record data and a 64-byte trailer.
Nothing in it is keyed or signed; every field the device looks at is attacker-controlled.

| Offset | Content |
|---|---|
| 0x00 | header: `0x12345678`, 0x10, 1, platform 0x20000, record count (+0x10), total length (+0x14), compatibility bytes (+0x1a, +0x1c, +0x1f), `0x12345678` (+0x3c) |
| 0x40 | records of 256 bytes: `path[128]`, `u32 size` (+0x80), `u32 offset` (+0x84), `u32 mode` (+0x88), padding |
| — | record data, back to back |
| −0x40 | trailer: `0x12345678`, …, `0x01000000` (+0x34), an unused dword (+0x38), `0x12345678` (+0x3c) |

**What the device "verifies"** — `SS_NETMAIN_UpdateFile`, VA 0x69568–0x695b0 and 0x6966c–0x6967c. The only
content-dependent tests are: header +0x00 / +0x3c and trailer +0x00 / +0x3c equal the public constant `0x12345678`,
record count ≠ 0, and the declared length equals the number of bytes received. The compatibility tests (bytes
+0x1a == 1, +0x1c == 0, +0x1f == 1, platform +0x0c, type bit +0x08) read the same unsigned header. The functions of
the update chain import only libc (`strcmp`, `strstr`, `sprintf`, `system`, `chmod`, `rename`, `symlink`, `fopen`, …);
OpenSSL is linked for HTTPS but nothing in the chain calls a digest or signature function.

![image](image/1.png)

**What is then written** — record dispatcher `SS_NETMAIN_Update_PathFileEx`, VA 0x69034:

- `strcmp(path, "run_once.sh") == 0` → the data is written to `/tmp/run_once.sh`, then `sprintf(buf, "chmod a+x %s;sh %s &")`
  and `system(buf)` (0x69258–0x69260) — **arbitrary commands as root**;
- any other name → `SS_NETMAIN_WriteFileToFlash(path, data, size)` (0x685a4): `fopen("<path>.upd", "w+b")`, write,
  `rename` to the target, `chmod 0777` (helper 0x9295c) — **arbitrary file overwrite**; `size == 0` deletes the target (`unlink`);
- names containing `uImage` / `rootfs.part` → raw erase and write of `/dev/mtd1` (0x68d6c / 0x68eb0); `en.tar` /
  `ix3000.tar` → web pages / the daemon itself are replaced; `mode == 0xA` → `symlink()` (0x69030).

![image](image/2.png)

## Proof of Concept

`poc/forge_udx.py` builds a valid package from scratch. The header/trailer fields are cloned from the public vendor
`part1.udx`; no secret is involved. Two records are added: `/tmp/b09_22_written_by_udx` (a text file, to show the
arbitrary file write) and `run_once.sh` (`poc/payload/run_once.sh`, a harmless script that prints its own `Uid` and
`id` and lists the files the package created).

```sh
cd cve_reports/Beward/DS07P-LP__B09-22
python3 poc/forge_udx.py build --like <part1.udx> --out poc.udx \
    --record "/tmp/b09_22_written_by_udx=poc/payload/note.txt" --record "run_once.sh=poc/payload/run_once.sh"
# -> poc.udx, 1515 bytes, sha256 85dffcb5fea65ac88cd158f71c5dcf427b95919cc75223d7073c6e26311b580b  (= poc/poc.udx)
```

Upload as the vendor page does (`sysupgrade.asp` `uploadFW()`): `POST /cgi-bin/upgrade_cgi?&<random>` with an HTTP
Digest `Authorization` header for the Administrator account and a `multipart/form-data` body whose file part is named
`poc.udx`. `poc/emu/run_poc.py` performs exactly this request (plus two negative controls) against the emulated
device; `poc/emu/reproduce.sh` runs the whole chain from the vendor ZIP in about one minute.

## Emulation Verification

Level 1 — full-system QEMU boot of the unmodified vendor program set (arch `armel`, ARMv7 Cortex-A7, soft-float
EABI5). `emu_boot_probe.py` reports `NoWebDaemon` for this firmware because the HTTP server is embedded in `ix3000`,
so the VM was booted directly (recipe from the Codex run in `emulation_evidence/`, see Verification notes):

```sh
bash poc/emu/reproduce.sh ~/FirmwareUpdateAudit/downloads/batch_09/beward/DS07P-LP_3.1.0.0.4.27.zip <new work dir> <run dir>
# qemu-system-arm 10.2.1 -name B09-22-run_final -M virt,highmem=off -cpu cortex-a7 -smp 2 -m 512M -accel tcg \
#   -display none -nodefaults -no-reboot -monitor none -kernel ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp \
#   -initrd guest.cpio -append 'console=ttyAMA0,115200 rdinit=/lab/init rootfstype=ramfs loglevel=4 panic=-1' \
#   -serial file:<run>/console.log -device virtio-rng-device \
#   -netdev user,id=lan,restrict=on,ipv6=off,net=10.0.2.0/24,hostfwd=tcp:127.0.0.1:<p1>-10.0.2.15:80,hostfwd=tcp:127.0.0.1:<p2>-10.0.2.15:2222 \
#   -device virtio-net-device,netdev=lan,mac=52:54:00:09:22:01 -pidfile <run>/vm.pid
```

Guest = the 333 files extracted from the three `.udx` parts (vendor `/usr/ix3000` byte-identical, sha256 `58d5906a…`),
a Debian armel userland (static BusyBox, glibc, libstdc++, libssl 1.0.0) and a lab init; no Hisilicon drivers, no MTD.
The vendor log line `MAIN VERSION[3.1.0.0.4.27] DS07P-LP Program Build time is Jul 21 2023 15:20:45` confirms the
daemon under test. Observed (run of 2026-12-29 08:48 CST, VM lifetime 51.9 s, raw logs in `poc/evidence/`):

| Step | Request | Result |
|---|---|---|
| 1 | `GET /` (no credentials), 32 s after launch | `HTTP/1.1 401 Unauthorized`, `WWW-Authenticate: Digest … qop="auth" … algorithm="MD5"`, `Server: IPCamera-Webs/2.5.0 PeerSec-OpenSSL/3.1.3-OPEN` |
| 2 | `POST /cgi-bin/upgrade_cgi` with `poc.udx`, **no** credentials | `401`; log `Request: /cgi-bin/upgrade_cgi?&e8ecc76a, invalid auth '' ''` |
| 3 | Digest `admin`/`admin` (account ix3000 itself wrote into the empty config at start-up) | `302 Redirect`, `Set-Cookie: login=1`; log `Request: /, userLevel = 3` |
| 4 | negative control A: `hdr[0x14]` = 99999 | `Request failed: The upgrade file is not correct!`; log `Invalid firmware file length 1515(99999)` |
| 5 | negative control B: `hdr[0x00]` = 0x12345679 | same response; log `Unable to update firmware, invalid header flags 12345679 12345678` |
| 6 | **PoC** `poc.udx` (1515 bytes) | `200 OK`, body `OK,Device is rebooting / Filename = poc.udx / Size = 1515 bytes` |

![image](image/3_emulation.png)

![image](image/4_emulation.png)

On the device side the forged package passed every check and was applied record by record
(`console.log:8169-8223`), and the `run_once.sh` record printed its markers on the guest console with
`Uid: 0 0 0 0 uid=0(root) gid=0(root)`; both files exist with mode `-rwxrwxrwx root root`. The daemon then performed
its normal post-upgrade reboot (`rebooting ...`, `reboot: Restarting system`).

![image](image/5_emulation.png)

| Static prediction | Observed |
|---|---|
| only magic words, record count and declared length are checked | controls A and B rejected with exactly the predicted log strings; PoC accepted although its header differs from vendor part1 in only 4 bytes (record count, length) and its trailer is a byte-for-byte copy (`poc/evidence/udx_headers.txt`) |
| `run_once.sh` record → `system("chmod a+x %s;sh %s &")` | script executed as root (uid 0) immediately after `SS_NETMAIN_WriteFileToFlash: /tmp/run_once.sh nWriteLen=785` (same log second) |
| other records → written to the named absolute path | `/tmp/b09_22_written_by_udx` (90 bytes) created by the daemon, mode 0777 |
| CGI needs an authenticated Administrator | unauthenticated upload → 401; `userLevel = 3` required and obtained with the factory-default account |

A second, independent run through `poc/emu/reproduce.sh` reproduced the same result (`poc/evidence/summary_reproduce.json`,
`console_marker_reproduce.txt`). No QEMU process was left behind.

**Not verified in emulation:** the flash paths (`uImage`/`rootfs.part` → `/dev/mtd1`, the VM has no MTD partition) and
the boot-time kernel flash; the ONVIF, FTP/TFTP-import and second-CGI entry points; HTTPS. The vendor kernel does not
boot on the QEMU `virt` machine, so a Debian kernel and a lab init were used; the daemon binary itself is unmodified.

### Verification notes

- Re-derived from the ZIP: sha256 of the ZIP and of the three `.udx` parts; `/usr/ix3000` re-extracted (`poc/unpack_udx.py`) and
  re-disassembled with capstone; PLT stubs resolved through `.rel.plt` (`poc/elf_plt.py`). All addresses of the original report
  (`state/batch_09_reports/B09-22/report.md`) were confirmed: magic checks 0x69568–0x695b0, strings 0x55e38c / 0x55e3c3, length
  check 0x6966c, dispatcher 0x69034 with `system` at 0x69260, `SS_NETMAIN_WriteFileToFlash` 0x685a4 (`%s.upd`, `w+b`, `rename`).
- The queue entry's `first_hit` (issue #5, TLS certificate upload) is a side finding; this report covers the main issue #1/#2.
- **Correction 1:** the trailer dword is at +0x38 and is `0x222dc227` (part1), `0xdcf11022` (part2), `0xec687de2` (part3); the original
  report's "part1/2 = 0x01000000, part3 = 0x687de201" is inaccurate (`0x01000000` is the word at +0x34 of all three parts). It matches no
  plain CRC32 of the file and is never read by the device — the conclusion is unchanged.
- **Correction 2:** the `run_once.sh` record is selected with an exact `strcmp`, not a substring match (claiming "path contains run_once.sh").
- **Refinement:** the original report could not see the default credentials ("not shipped in this package"). In emulation the web server
  enforces HTTP Digest on every path, and the account ix3000 writes at first start ("load default parameters") is `admin`/`admin`.
- **Emulation:** the Codex evidence (`emulation_evidence/`) only shows the daemon running and answering `401 Digest`; it never logged in or
  uploaded. The live PoC above was run for this report on top of Codex's unpack/build scripts (`poc/emu/fetch_runtime.sh`, `build_initramfs.sh`).

## Impact

An attacker with Administrator access to the web interface — or anyone on a network where the device still has its factory-default
`admin`/`admin` account — can execute arbitrary commands as root through a forged update package. Because records can also overwrite
`/bin/busybox`, the init scripts, the daemon itself or the kernel/rootfs flash, the compromise is persistent across reboots, password
changes and configuration resets, and gives full control of the device (door-station relay, SIP account, credentials, video/audio streams,
network position). The unsigned FTP/TFTP import additionally lets a man-in-the-middle substitute a package without knowing any credential.

## Suggested Remediation

1. Sign every `.udx` package (e.g. RSA/ECDSA over a digest of header + directory + data) with a vendor key that is not present in the
   firmware, and verify the signature in `SS_NETMAIN_UpdateFile` over the whole file *before* any record is written or flashed; reject the
   package on any failure. A per-device or per-model identifier in the signed data prevents cross-model packages.
2. Remove the `run_once.sh` → `system()` mechanism and do not derive target paths or symlinks from archive-controlled strings; restrict
   records to an allow-list of destinations.
3. Fetch remote updates only over TLS with certificate validation (and pinning), and require a strong, non-default Administrator password
   at first login.

## References

- Firmware URL: https://data.nag.wiki/Beward/DS07P-LP/DS07P-LP_3.1.0.0.4.27.zip
- Firmware ID: B09-22
- Original analysis: `state/batch_09_reports/B09-22/report.md` (verdict `NO_VERIFY`)
- Related report, same vendor update format in an older model: `cve_reports/Beward/B102S__B02-23` (Beward B102S 3.1.0.0.3.18)
- PoC and evidence: `poc/README.md`, `poc/evidence/`, `emulation_evidence/README_run.md`
