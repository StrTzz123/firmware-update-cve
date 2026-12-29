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

## CVE Submission Summary
The Uniview IPC2325LBR3-SPZ28-D firmware updater performs no cryptographic signature verification: its only integrity gate is an MD5 digest supplied inside the untrusted update package itself. An attacker who can intercept the camera's plaintext-HTTP cloud update or deliver a package through the upgrade interface can install a forged root filesystem and execute persistent code as root. Full-system emulation with the unmodified vendor updater confirmed both the forged-package acceptance and subsequent execution of a root payload at boot.

- **Affected Product & Firmware:** Uniview IPC2325LBR3-SPZ28-D; `IPC_D1202-B0007P72D1904C82` / `DIPCV100R002B02D007SP72C82` (built 2021-03-09; SHA-256 `4e4cc399bbc5ccd5be60725573ffc85819c74570b2069b893c41b5710394eafa`).
- **Vulnerability Type & CWE:** Missing firmware signature verification and cleartext update delivery — CWE-494 (Download of Code Without Integrity Check) and CWE-319 (Cleartext Transmission of Information). CVSS 3.1: 8.1 (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function:** `/program/bin/update_move` (invoked as `/tmp/bin/update`), MD5 check routine at `0x13b60`, plus `/program/bin/update_http` and the `sdk_update` cloud update path.
- **Attack Vector & Preconditions:** Network-adjacent/on-path attacker intercepting or spoofing the plain-HTTP EzCloud endpoint (no credentials or user interaction; `AC:H`), or an attacker with Web upgrade credentials (`PR:H`). The `-http` and `-z` update modes bypass even the package MD5 check.
- **Confirmed Impact:** Arbitrary firmware installation, persistent root code execution at boot, downgrade to vulnerable releases, video/audio interception, LAN pivoting, or device bricking.

## Summary
The firmware package for the Uniview IPC2325LBR3-SPZ28-D camera contains no signature, key or certificate of any kind. The device updater
(`/program/bin/update_move`, started as `/tmp/bin/update`) accepts the kernel image (`uimage.bin`) and the SquashFS root filesystem
(`program.bin`) after two plain-text checks only: the MD5 of the file must equal a digest string, and version strings must compare. Both values
are read from `VERSION`, a text file that is part of the very same package, so whoever can deliver a package decides what passes the check.
An attacker therefore flashes an arbitrary rootfs and runs code as root at every boot. Full-system emulation confirmed that the unmodified vendor updater rejected a modified image with the vendor's `VERSION` digest but accepted the identical image once its MD5 was substituted into `VERSION`, and that the cloud path downloads over plain HTTP before invoking `update -tftp 0.0.0.0 all -f -nf`.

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
- A separate `md5sum -c md5.in` routine (`0x13d78`; `strcmp(line, "<file>: OK")` at `0x13ef0-0x13fc2` returns 0 and prints "chkSum OK"
  on equality) has no caller inside `update_move`; `mwareserver` implements the `md5.in` check for the Web path.
- At regular boot, `/tmp/bin/update` is set up by `mware_init.sh` (symlink at line 9, copy at line 134; `init.sh:49` belongs only to the
  no-electronic-label branch). The MD5 of `u-boot.bin` is listed in `VERSION_uboot`, not `VERSION`, and none of the updater's three
  checksum calls covers `u-boot.bin`.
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

Device side (emulated camera, see `## Emulation Verification`), command used by the cloud daemon:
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

Reproduce locally (requires `7z`, `unsquashfs`, and ARM QEMU support; about 2.5 minutes, one VM at a time):
```
FW=/path/to/IPC_D1202-B0007P72D1904C82.zip
mkdir _work && cd _work && 7z x -oouter "$FW" && (umask 0; unsquashfs -d image outer/program.bin) && \
  unsquashfs -d rootfs outer/program.bin && cd ..
bash poc/static_evidence.sh "$FW" _work      # static evidence transcript
bash poc/emu/run_all.sh            # build forged package, boot #1 (tests A-G), boot #2 (accepted image)
python3 -I poc/make_shots.py "$PWD" # screenshots from the real artifacts
rm -rf _work image/*.html poc/__pycache__    # scratch and shot.py side files
```
Raw captures are kept in `poc/emu/evidence/` (`updater_console.txt`, `cloud_requests.log`, `forged_boot_console.txt`, `forge_result.json`).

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

## Emulation Verification
- **Environment: full-system QEMU** (`qemu-system-arm 10.2.1 -M virt,highmem=off -cpu cortex-a7 -smp 2 -accel tcg,thread=multi -m 768M`), Debian
  kernel `vmlinuz-6.1.0-50-armmp`, vendor rootfs (armhf/uClibc) as initramfs with `rdinit=/lab/init`, which execs the firmware's own
  `/sbin/init` (BusyBox init -> rcS -> `/program/bin/init.sh`). The firmware itself copies `update_move` to `/tmp/bin/update` during this boot.
  Test harness configuration: driver script `/lab/poc.sh` (started by an additional `inittab` entry), a `reboot` shim to keep the VM running
  between test cases, and for the network test a virtio NIC plus an `/etc/hosts` entry mapping `ezcloud.uniview.com` to a local stand-in server.
  The network test runs inside `unshare -Urn` with `-netdev user,...,restrict=off,net=192.168.0.0/24,host=192.168.0.2`.
- **Command:** `bash poc/emu/run_all.sh` (driver `poc/emu/run_vm.py`, full argv in `poc/emu/evidence/qemu_argv_updater.txt`).
- **Observed (serial console and HTTP server logs):**

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Verified behavior | Observed result |
|---|---|
| MD5 of the file compared with `VERSION` field 3 | Tests A and C printed `Program.bin chkSum OK`; test B was refused with `Program.bin chkSum Fail` and exit 1 |
| Expected digest comes from the package | The identical modified image was refused with vendor `VERSION` (B) and accepted after re-stamping its MD5 in `VERSION` (C) |
| `-nf` does not bypass the MD5 check | Test B was refused although `-nf` was supplied |
| Accepted image reaches `flashwrite` | Issued `flashwrite /tmp/update/program.bin /dev/mtd_program` |
| Cloud update uses plain HTTP and forced install | Stand-in server logged `GET /B16-10/update_http.zip HTTP/1.1` and `Host: ezcloud.uniview.com`; `update_http` downloaded the archive and the verbatim `sdk_update` command installed it |
| Accepted image boots and executes attacker code | Booting the rootfs re-extracted from the accepted image ran `[RCS]: /etc/init.d/S99b1610poc.sh` -> `B16-10-POC-HOOK: running as uid 0` |
| `-http`/`-z` skip the digest check | Test G with stale `VERSION` produced no `chkSum` line and invoked `flashwrite` |

Raw captures are stored in `poc/emu/evidence/` (`updater_console.txt`, `cloud_requests.log`, `forged_boot_console.txt`, `forge_result.json`).

## References
- Firmware URL: https://ftp.asm.cz/Uniview/IPC2325LBR3-SPZ28-D/firmware/IPC_D1202-B0007P72D1904C82.zip
- Firmware ID: B16-10
- Related report (same vendor, NVR platform): `cve_reports/Uniview/NVR302-08S-P8__B11-21`
