# Uniview IPC2325LBR3-SPZ28-D — the firmware updater verifies no signature: its only integrity gate is an MD5 that ships inside the update package itself (CWE-494)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); also CWE-319 (Cleartext Transmission of Information) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` (automatic cloud channel: the attacker must be on the camera's path to the cloud or spoof its name, no account or user action; via the Web upgrade page the vector is `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` = 7.2) |
| Affected firmware | `IPC_D1202-B0007P72D1904C82.zip` (`IPC_D1202-B0007P72D1904C82` / `DIPCV100R002B02D007SP72C82`, built 2021-03-09) |
| SHA-256 | `4e4cc399bbc5ccd5be60725573ffc85819c74570b2069b893c41b5710394eafa` |
| Vendor | Uniview |
| Firmware ID | B16-10 |
| Report date | 2026-12-29 |

## Summary
The firmware package for the Uniview IPC2325LBR3-SPZ28-D camera contains no signature, key or certificate of any kind. The device updater
(`/program/bin/update_move`, started as `/tmp/bin/update`) accepts the kernel image (`uimage.bin`) and the SquashFS root filesystem
(`program.bin`) after two plain-text checks only: the MD5 of the file must equal a digest string, and version strings must compare. Both values
are read from `VERSION`, a text file that is part of the very same package, so whoever can deliver a package decides what passes the check.
An attacker therefore flashes an arbitrary rootfs and runs code as root at every boot. This was confirmed in full-system QEMU: the vendor updater
rejected a modified image while the vendor digest was still in `VERSION`, and accepted the identical image as soon as the digest in `VERSION` was
replaced by the MD5 of the modified image, then handed it to the flash stage. The vendor cloud downloader was also replayed: it fetches the package
over plain HTTP and the updater installs it with the forced command `update -tftp 0.0.0.0 all -f -nf`.

## Vulnerability Details

### 1. The only "integrity material" is an MD5 list inside the package
![image](image/3.png)

`IPC_D1202-B0007P72D1904C82.zip` (store-mode zip) holds `uimage.bin`, `program.bin` (SquashFS 4.0, xz), `u-boot.bin`, `customize.zip`,
`VERSION`, `VERSION_uboot`, `verinfo.ver`, `matchtable.csv`. `VERSION` is three lines of text; the digest fields are plain MD5 values that
match the shipped files. There is no `.sig`, `.pem`, `.crt` or key file, and `update_move` contains no signature or public-key primitive
(its only string matching such keywords is the `errno` text of "assign").

### 2. The updater: `md5sum` against the digest found in the same package
![image](image/2.png)

`/program/bin/update_move` is a stripped, statically linked ARM ELF32 (uClibc) binary; virtual addresses below are file offset + 0x10000.
- `VERSION` is parsed with `sscanf(line, "VER_COMP %64s VER_NEW %64s %32s", ...)` (format string @0x2c880; calls at 0x13a52 for `uimage.bin`,
  0x13a8a for `program.bin`). The third field — the digest — is stored in the updater's context for later comparison.
- The check routine at 0x13b60 builds `md5sum <file> | awk '{print $1}' > <dir>/md5.out` (string @0x2c8f8), runs it with `system()` at 0x13c18,
  reads `md5.out` back and compares the result with the expected digest using `strncmp(computed, expected, 0x20)` at 0x13d44. A mismatch
  prints "Program.bin chkSum Fail" and returns 1; a match prints "Program.bin chkSum OK" and returns 0. The `mv ... && md5sum md5.temp`
  variant (@0x2c924) is a double MD5 taken only when the device's platform string is `ITSV500R002B12`.

![image](image/1.png)

- Before flashing, the updater calls this routine for the kernel (0x14514), `program.bin` (0x145cc) and the mobile image (0x14636). On
  failure it prints `kernel/program/mimage checksum fail`, clears the image flag and returns 8 (0x145d6-0x145ee). On success it runs
  `flashwrite /tmp/update/program.bin /dev/mtd_program >/dev/null 2>>/var/log/update.log` (string @0x2c67c, issued at 0x1353a; kernel
  @0x2c56c/0x1337c, U-Boot @0x2c758/0x13678) and reboots.
- There is no decode or decrypt step either: both "DecodeProgramImage" routines (0x14db0, 0x14dc8) are stubs that just `return 1`.
- Nothing checks the image again after flashing: the kernel (Linux 3.18.30, MStar Infinity3) mounts the `program` partition as a plain
  SquashFS root; the decompressed kernel image contains no dm-verity strings at all.

### 3. How a package reaches the device
- **Cloud OTA (no credentials, no user action).** `sdk_update` holds the HTTP client strings `GET %s HTTP/1.1` / `Host: %s` (file offsets
  0x7040/0x7051), the download target `/tmp/update/update_http.zip` (0x7074) and the install commands `update -tftp 0.0.0.0 all -f -nf
  1>>/var/log/update.log 2>&1` (0x713c) and `update -tftp 0.0.0.0 all u-boot.bin -f -nf ...` (0x7100). The cloud name is compiled into
  `mwareserver` as `http://ezcloud.uniview.com` and `http://en.ezcloud.uniview.com` (0x25575c/0x25573c) — plain HTTP. The downloader
  `/program/bin/update_http` (format `update_http URL FILE_PATH`) uses raw `socket/connect/send/recv` and links only `libc.so.0`.
  `-f` ("force update and ignore version", flag set at 0x12cb0) is always present, so the installed version does not matter.
- **Web / LAPI upgrade (device credentials).** `mwareserver` runs `update -tftp 0.0.0.0 %s 1>>%s 2>&1` (0x231b90) after its own
  `md5sum -c /tmp/update/md5.in` check (0x23ad50, "Check md5 Fail, Md5In[%s], Md5Out[%s]" 0x23ae1c) — the same package-supplied MD5.
- **`-nf` is a no-op.** It only clears a flag at ctx+0x1fac (parsed at 0x12d4c) that no code of `update_move` reads; it does not weaken or
  strengthen anything. The cloud command therefore still performs the MD5 comparison (shown in test B below).
- **Extra finding: two transfer modes skip the digest entirely.** With the protocols `-http` (0x11ecc) and `-z` (0x11f1c) the updater sets a
  guard at ctx+0x1c98, and the three checksum calls at 0x14514/0x145cc/0x14636 are skipped when it is non-zero. In test G below a modified
  image with the vendor's stale digest in `VERSION` went straight to the flash stage.

## Proof of Concept
Attacker side (`poc/forge_b16_10.py`, stdlib + `mksquashfs`): unpack `program.bin`, add `/etc/init.d/S99b1610poc.sh`
(`poc/rootfs_hook/`), repack to `Program.tampered.bin`, copy `VERSION` and replace the `program.bin` digest with the MD5 of the new image.
No key or secret is needed; the image is reproducible (MD5 `b92044588402c7ce076cd710c6a5c8df` for this build, vendor `3f1f553f39253a52476113818fd7772d`).

Device side (emulated camera, see next section), command used by the cloud daemon:
```
update -tftp 0.0.0.0 all -f -nf
```

| Test | `/tmp/update` content | Result of the vendor updater |
|---|---|---|
| A | vendor package | `Program.bin chkSum OK` x2 -> flash stage |
| B | modified `program.bin`, **vendor** `VERSION` | `Program.bin chkSum Fail`, `program checksum fail`, exit 1 |
| C, D | modified `program.bin`, `VERSION` with re-stamped MD5 | `Program.bin chkSum OK` -> `flashwrite /tmp/update/program.bin /dev/mtd_program` |
| F | attacker zip fetched by `update_http` over HTTP, unpacked | same as C with the verbatim `sdk_update` command |
| G | modified image + stale `VERSION` via `update -http ...` | no checksum at all, straight to `flashwrite` |

Reproduce on the server (iotverify conda env in `PATH`, about 2.5 minutes, one VM at a time):
```
FW=$HOME/FirmwareUpdateAudit/downloads/batch_16/uniview/IPC_D1202-B0007P72D1904C82.zip
mkdir _work && cd _work && 7z x -oouter "$FW" && (umask 0; unsquashfs -d image outer/program.bin) && \
  unsquashfs -d rootfs outer/program.bin && cd ..
bash poc/static_evidence.sh "$FW" _work      # static evidence transcript
bash poc/emu/run_all.sh            # build forged package, boot #1 (tests A-G), boot #2 (accepted image)
python3 -I poc/make_shots.py "$PWD" # screenshots from the real artifacts
rm -rf _work image/*.html poc/__pycache__    # scratch and shot.py side files
```
Raw captures are kept in `poc/emu/evidence/` (`updater_console.txt`, `cloud_requests.log`, `forged_boot_console.txt`, `forge_result.json`).

## Emulation Verification
- **Level: full-system QEMU** (`qemu-system-arm 10.2.1 -M virt,highmem=off -cpu cortex-a7 -smp 2 -accel tcg,thread=multi -m 768M`), Debian
  kernel `vmlinuz-6.1.0-50-armmp`, vendor rootfs (armhf/uClibc) as initramfs with `rdinit=/lab/init`, which execs the firmware's own
  `/sbin/init` (BusyBox init -> rcS -> `/program/bin/init.sh`). The firmware itself copies `update_move` to `/tmp/bin/update` during this boot.
  Lab additions only: the driver `/lab/poc.sh` (started by one extra `inittab` line), a `reboot` shim that keeps the VM alive between tests,
  and for the network test a virtio NIC plus an `/etc/hosts` entry mapping `ezcloud.uniview.com` to the stand-in cloud (the image has no
  `/etc/hosts`). The network test runs inside `unshare -Urn` (loopback-only namespace) with `-netdev user,...,restrict=off,net=192.168.0.0/24,host=192.168.0.2`.
- **Command:** `bash poc/emu/run_all.sh` (driver `poc/emu/run_vm.py`, full argv in `poc/emu/evidence/qemu_argv_updater.txt`).
- **Observed (serial console):**

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Static finding | Dynamic result |
|---|---|
| MD5 of the file compared with `VERSION` field 3 | confirmed: A and C pass, B is refused with exit 1 |
| Expected digest is attacker-controlled | confirmed: same image refused (B) and accepted (C) depending only on `VERSION` |
| `-nf` has no effect on the check | confirmed: B is refused although `-nf` is given |
| Accepted image is handed to `flashwrite` | confirmed up to the call: `flashwrite /tmp/update/program.bin /dev/mtd_program` is issued |
| Cloud path is plain HTTP and forced | downloader and updater commands confirmed; `GET /B16-10/update_http.zip HTTP/1.1`, `Host: ezcloud.uniview.com` seen by the stand-in server |
| Accepted image boots and runs attacker code | confirmed: boot #2 of the rootfs re-extracted from the accepted image: `[RCS]: /etc/init.d/S99b1610poc.sh` -> `B16-10-POC-HOOK: running as uid 0` |
| `-http`/`-z` skip the digest | confirmed: test G, stale `VERSION`, no `chkSum` line, `flashwrite` invoked |
| Web upgrade page, live EzCloud polling, default password | not exercised (see limitations) |

- **Not emulated:** the flash write itself (the harness kernel has no MTD map driver, so `/dev/mtd_program` does not exist and the vendor
  `flashwrite` stops with "Is a directory"); the boot-time IPL authentication of U-Boot/kernel (`u-boot.bin` contains
  "Authenticate UBOOT/KERNEL failed" and CRC32 strings, strength not reversed); the EzCloud notification format (the cloud's answer was
  replaced by serving the zip directly); Web/LAPI/ONVIF authentication. The Codex record in `emulation_evidence/` shows why the vendor web
  application could not be used: `emu_boot_probe.py` returns `NoWebDaemon`, the vendor 3.18.30 kernel prints nothing on `-M virt`, and
  `mwareserver` exits with `Open /dev/manuparse failed ... DRV_Load Base fail` without its board driver module.

## Impact
An attacker who can answer the camera's cloud request, or who holds Web credentials, installs an arbitrary firmware image: persistent code
execution as root on the camera (backdoor, video/audio interception, credential theft, pivot into the LAN) and, with `-f`, an unobstructed
downgrade to a release with known vulnerabilities. A corrupt image can also render the device unusable (the U-Boot image is flashed without any digest check at all).

## Suggested Remediation
1. Sign `program.bin`, `uimage.bin` and `u-boot.bin` (e.g. ECDSA/RSA over SHA-256) and verify the signature in `update_move` against a
   vendor public key stored outside the update package **before** any `flashwrite`; reject unsigned or badly signed images on every path
   (Web, LAPI/ONVIF, cloud, CLI, including the `-http`/`-z` modes).
2. Have the bootloader/kernel authenticate the rootfs and kernel partitions (the IPL already has an authentication hook), so an unsigned
   image cannot boot.
3. Serve the cloud update over TLS with certificate validation, drop the unconditional `-f`, and add anti-rollback (reject versions older than the installed one).

## Verification notes
Everything above was re-derived from the firmware on the server (capstone disassembly, `strings -t x`, QEMU runs of 2026-12-29 02:46-02:48 CST).
Corrections to the original analysis report (`analysis_batch_16/runs/B16-10/report.md`):
1. It states that the comparison at 0x13ef0-0x13fc2 prints "chkSum Fail" when the strings are equal. It is the other way round:
   `strcmp(line, "<file>: OK") == 0` -> "chkSum OK", return 0. Also, that routine (0x13d78, `md5sum -c md5.in`) has no caller inside
   `update_move`; the three flash call sites use the routine at 0x13b60 instead. The `md5.in` form is implemented by `mwareserver` for the Web path.
2. It leaves the meaning of `-nf` open and associates it with the checksum-skip guard. `-nf` only clears ctx+0x1fac, which is never read; the
   guard at ctx+0x1c98 is set by the `-http` and `-z` protocols. Test B and test G confirm both dynamically.
3. `/tmp/bin/update` is cited with `init.sh:49`; that line belongs to the "no electronic label" branch. The regular boot uses
   `mware_init.sh:9` (symlink) and `mware_init.sh:134` (copy).
4. The MD5 of `u-boot.bin` is listed in `VERSION_uboot`, not in `VERSION`; none of the updater's three checksum calls covers `u-boot.bin`.
5. Confirmed unchanged: no signature material in the package; `DecodeProgramImage` stubs return 1; `-f` forces the update; kernel not analysed
   beyond strings (no IKCONFIG, no dm-verity strings). The default password `admin/123456` quoted there is a string observation that was not verified.

## References
- Firmware URL: https://ftp.asm.cz/Uniview/IPC2325LBR3-SPZ28-D/firmware/IPC_D1202-B0007P72D1904C82.zip
- Firmware ID: B16-10
- Related report (same vendor, NVR platform): `cve_reports/Uniview/NVR302-08S-P8__B11-21`
