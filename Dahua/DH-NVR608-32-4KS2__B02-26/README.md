# Dahua DH-NVR608-32-4KS2 — Unsigned firmware update: a key-less CRC-32 is the only check, the package's `extended_script.sh` runs as root

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); also CWE-345, CWE-798, CWE-73 |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `527016_DH_NVR6XX-4KS2_Eng_StartUp_12Language_V3.210.0000.0.R.20170711.bin` (V3.210.0000.0, build 2017-07-11) |
| SHA-256 | `1b9d82918a84b245f2b9a9d4f403d55f753019df8d0dc01f43dbe73f45dc9abc` |
| Vendor | Dahua |
| Firmware ID | B02-26 |
| Report date | 2026-12-29 |

## CVE Submission Summary
Dahua NVR6XX-4KS2 firmware never cryptographically authenticates update packages: integrity is gated solely by a key-less CRC-32. An attacker-supplied package can execute an embedded shell script as root and write arbitrary files before flashing begins. Full-system emulation with unmodified vendor binaries confirmed forged-package acceptance, root script execution (`uid=0`), and attacker-chosen file creation.

- **Affected Product & Firmware:** Dahua `DH-NVR608-32-4KS2` (`DH-NVR6XX-4KS2` series), firmware `V3.210.0000.0.R.20170711` (Linux 4.2.0, x86-64).
- **Vulnerability Type & CWE:** CWE-347 (Improper Verification of Cryptographic Signature), with CWE-345, CWE-798 (hard-coded `dahua`/`dahua` daemon login), and CWE-73 (package-controlled file paths).
- **Vulnerable Component / Function:** `/usr/local/bin/upgraded` (`GetHeader` `0x40f0b7`, `upgradeV` `0x40dd61`, `DoUpdate` `0x40df91`) and the same verification/update code in Web binary `Challenge` (`CRPCUpgradeRequestHandler`).
- **Attack Vector & Preconditions:** Network upgrade daemon on TCP/3800 (login `dahua`/`dahua`; service not enabled in default boot scripts, hence `AC:H`), or an administrator installing a forged package through the Web UI upgrade endpoint.
- **Confirmed Impact:** Unauthenticated (on reachable TCP/3800) or malicious-package root code execution via `extended_script.sh`, arbitrary file overwrite via `item.path`, backdoored kernel/rootfs installation with no anti-rollback check, and device reboot. CVSS 3.1: `8.1` (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`).

## Summary
The firmware update path of Dahua NVR6XX-4KS2 recorders (Linux 4.2.0, x86-64) never authenticates an update
package. A `DHI7` container is accepted after a magic check and a key-less CRC-32 over its payload
(`/usr/local/bin/upgraded`, and the same code inside the Web application `Challenge`). Everything else in the
package is therefore attacker-controlled: with `need_check_script` set, the trailing `extended_script.sh` is
written to `/tmp` and executed by the root updater before anything is flashed, and items of type
`bin`/`rootfs`/`dom_bin`/`dom_data`/`bios` are written to a package-chosen path. The network upgrade daemon
(`upgraded`, TCP/3800) additionally accepts the hard-coded credential `dahua`/`dahua`, so no device account is
needed in deployments/states where `upgraded` is running (its init script `/etc/init.d/upgrade-server` is not
started by default in `rcS.d` or `/etc/autorun_nvr.conf`, hence `AC:H`; the standard Web UI upgrade path uses
the same CRC-only verifier behind administrator login). Full-system QEMU emulation with unmodified vendor
binaries confirmed that a forged package passed the check, its script ran as `uid=0`, and an arbitrary file
was created.

## Vulnerability Details
**Target.** Ext2 RAM-disk rootfs (`svr_image.gz`, a one's-complement-obfuscated gzip) and `bzImage` from the
package; `/usr/local/bin/upgraded` (static x86-64, stripped, sha256 `0bf90f6b…`), `/usr/local/bin/Challenge`
(x86-64, stripped, sha256 `34e16e02…`), `/usr/local/bin/update` and `dom_update` (i386, with symbols).
All addresses are virtual addresses of `upgraded` unless `Challenge` is named.

**Container layout** (little-endian; `poc/unpack.py`): `0x00` `DHI7`+version, `0x14` dependency, `0x24` vendor,
`0x34` machine, `0x44` language; two item records of 0x128 bytes at `0x54` and `0x17C`
(version[16], type[16], offset u32, size u32, path[256]); `0x2A4` CRC-32, `0x2A8` total size, `0x2AC`
`need_check_script`, `0x2B0` script offset/size/path; payload starts at `0x3BC`.

**Only integrity check — GetHeader** (`0x40f0b7`–`0x40f1bb`; `Challenge` `0x15de183`–`0x15de25a`).
Byte 0/1 must be `D`/`H` or `P`/`K` and bytes 2–3 `I7` (`DHI7`, or `PKI7`: the daemon rewrites `DH` to `PK`
when a file arrives over TCP/3800, `0x401b56`). A CRC-32 table loop runs over `[0x3BC, total_size)` with the
register starting at 0 and no final XOR (so it is not `zlib.crc32`: for the vendor package it yields
`0x5590d2c4` rather than zlib's `0x53e5fd45`); the result is compared with `header+0x2A4` at
`0x40f184`–`0x40f1b6`. A bad magic returns -3 (`0x40f0f6`); a CRC mismatch only logs `File checksum invalid`
and returns -4. The daemon's caller treats every return value except -1 as success (`0x400777`) and proceeds
to reboot even after a rejected package. The upgrade path (GetHeader → upgradeV → DoUpdate) calls only
open/write/close/statfs/sprintf/system: no signature or MAC value exists in the container, and the
version/dependency fields are printed but never compared (no downgrade protection). No reference to the two
short blobs at `0x2D0`/`0x300` appears in the update code.

![image](image/1.png)

**Package-controlled script — upgradeV** (`0x40dd61`–`0x40dec9`; `Challenge` `0x15dce2d`–`0x15dd061`).
If `header+0x2AC == 1`, the path at `header+0x2B8` (`/tmp/extended_script.sh`) is created with mode 0777, the
`header+0x2B4` bytes at `header+0x2B0` are written to it, and `system("<path> > /tmp/script_result")` is
called. The upgrade continues when `/tmp/script_result` contains `UpgradeSupport=1`.

![image](image/2.png)

**Package-controlled file writes — DoUpdate** (`0x40df91`–`0x40ecae`; `Challenge` `0x15dd061`–`0x15ddd75`):

| item `type` | destination | handler |
|---|---|---|
| `kernel` | fixed: `/mnt/dom_bin/bzImage` or `/dev/mtdblock0/linux-dev/vmlinuz`, else `unknow path` | `0x40dfb6`–`0x40e079` |
| `firmware`, `bootloader` | fixed mtdblock paths | `0x40e0a4`–`0x40e163` |
| `bin`, `bios` | **`item.path` unchecked**, `open(path, O_RDWR\|O_CREAT\|O_TRUNC, 0777)` | `0x40e1c8`, `0x40e330` |
| `rootfs` | **`item.path` unchecked**, `open(path, 0x242, 0644)` | `0x40e168` |
| `dom_bin`, `dom_data` | **`item.path` unchecked** after `system("umount -f …")`, `open(path, O_RDWR\|O_CREAT)` | `0x40e207`, `0x40e27c` |

For `bios` the path is also formatted into `system("/usr/local/bin/BIOS/flashit_s.sh %s -all -mc -n")`.
Nothing is read back after the write; the device is rebooted when the loop ends.

![image](image/3.png)

**Entry points.**
1. TCP/3800, `/usr/local/bin/upgraded` (bind `0.0.0.0:3800`, `0x4022a3`). 32-byte message header: `[0]` cmd,
   `[4:8]` body length, `[8:16]` user, `[16:24]` password, `[0xa]` tag, `[0x1c]` total size. Login (cmd `0xa0`)
   compares user and password with the compiled-in string `dahua`/`dahua` first (`0x400f0a`–`0x400f49`) and
   only then reads `/mnt/mtd/Config/passwd`. `start` (cmd `0xc7`, total size) → data blocks (cmd `0xc7` +
   ≤0x420 bytes) → `End` tag → GetHeader → upgradeV.
2. Web UI: `Challenge` class `CRPCUpgradeRequestHandler` (`/RPC2_Upgrade`, `/RPC2_Remote_Upgrade`,
   `upgrader.appendData`) uses the same GetHeader/upgradeV code (administrator session required).
3. Local CLI: `update -f <file> [--nocrc]` (CRC optional) and `dom_update -f <file>` (no CRC function at all).

## Proof of Concept
`poc/forge.py` rebuilds the container from the vendor header with the vendor CRC formula: item 0 = the vendor
kernel to `/mnt/dom_bin/bzImage`, item 1 = type `bin` with 57 attacker bytes to `/tmp/poc_item_write`, and a
replaced `extended_script.sh` that records `id -u` in `/tmp/pwned` and prints `UpgradeSupport=1`.

```sh
FW=~/FirmwareUpdateAudit/downloads/batch_02/dahua/527016_DH_NVR6XX-4KS2_Eng_StartUp_12Language_V3.210.0000.0.R.20170711.bin
python3 poc/unpack.py "$FW" _work/x                                   # header dump, bzImage, rootfs.img (ext2)
debugfs -R 'dump /usr/local/bin/upgraded _work/x/upgraded' _work/x/rootfs.img
python3 poc/forge.py check "$FW"                                      # vendor CRC 0x5590d2c4 reproduced
python3 poc/forge.py make "$FW" _work/poc_forged.bin                  # sha256 1e3562713df11e65f4130d85f6fb00d1…
python3 poc/forge.py make "$FW" _work/poc_stale_crc.bin --stale-crc   # negative control
bash poc/emu/build_vm.sh _work/x _work/vm                             # DOM disk + rootfs copy with /labinit observer
python3 poc/emu/run_vm.py --vm _work/vm --out _work/runB --pkg forged=_work/poc_forged.bin --neg-login
```
`poc/reproduce.sh <firmware.bin>` runs the whole chain from an empty `_work/` (negative control, PoC, and the
stand-alone client `python3 poc/emu/poc_3800.py <host> <port> <package>`); its log of 2026-12-29 is
`poc/emu/evidence/reproduce.log`. `poc/make_shots.py` renders the screenshots from the binaries and logs.

## Impact
An attacker who can reach the upgrade daemon, or who can get any administrator to install a repackaged file,
runs arbitrary code as root on the recorder before the flash even starts, can overwrite any file (types above,
including boot files on the DOM partition) and install a backdoored kernel/rootfs with no downgrade
restriction: full control of the device, its video storage and credentials, plus a persistent foothold on the
network. A corrupt or malicious package also reboots the device whether or not it is accepted.

CVSS: Primary score `8.1` (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`) models the unauthenticated
TCP/3800 `upgraded` path (`dahua`/`dahua`) with `AC:H` because `/etc/init.d/upgrade-server` is not enabled
by default boot scripts (`rcS.d` / `/etc/autorun_nvr.conf`) and exposure of port 3800 on deployed recorders
depends on runtime invocation of the service. Through the standard administrator Web UI upgrade endpoint
(`Challenge` `/RPC2_Upgrade`), the score is `7.2` (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`).

## Suggested Remediation
1. Sign the package (e.g. RSA/ECDSA over a digest of the whole header-with-zeroed-signature plus payload) and
   verify the signature with a public key stored in the device before `upgradeV`/any write; reject unsigned data.
2. Remove the `extended_script.sh` execution and the free-form `item.path`; never pass package strings to
   `system()`. Drop the compiled-in `dahua`/`dahua` login and add an anti-rollback (minimum version) check.
3. Until fixed: do not install firmware from untrusted sources and restrict TCP/3800 to a management network.

## Emulation Verification
- **Level:** full_system. QEMU 10.2 (`qemu-system-x86_64 -machine q35 -cpu host -accel kvm -smp 4 -m 3072`),
  the package's own `bzImage` as `-kernel`, and the rootfs item decoded, extended by the single `/labinit` file
  described below and re-encoded the same way, as `-initrd`
  (`-append 'console=ttyS0,115200 root=/dev/ram0 rw ramdisk_size=327680 panic=-1 init=/labinit'`), a throwaway
  512 MiB DOM disk (`snapshot=on`) holding the vendor kernel/rootfs files, and
  `-netdev user,restrict=on,…,hostfwd=tcp:127.0.0.1:38535-192.168.1.108:3800`. Full command line:
  `poc/emu/evidence/runB_forged/qemu.cmd`; logs of both runs in `poc/emu/evidence/`.
- **Instrumentation (disclosed):** vendor kernel, rootfs and binaries are byte-identical to the firmware. The
  only change is one added file, `/labinit`, in a scratch copy of the RAM-disk image: it waits for the vendor
  boot (runlevel 3), runs the unmodified `/usr/local/bin/upgraded` with its output on the second serial port and
  reports the files the PoC leaves behind. The hook is used to launch the daemon because `/etc/autorun_nvr.conf`
  and `rcS.d` do not start `upgrade-server` by default.
- **Observed, forged package (`poc/emu/evidence/runB_forged/`):** login `dahua`/`wrong-password` → reply
  `[8]=1`, `UPGRADED_MSG: Account not exist!`; login `dahua`/`dahua` → reply `[8]=0`, `Login success!`;
  6,504,403 bytes uploaded → `Download Complete` → `file CRC checksum: 0x5b389718` (attacker value) →
  `Leave GetHeader` → `ungrade using scriptFile` / `script support ungrade` →
  `Open file:/tmp/poc_item_write type:bin OK`, `write Fd=7 Size=57` → `System upgrade done!` / `update ok` →
  `will reboot system`. Guest: `/tmp/pwned` = `B02-26 POC: package script executed as uid=0 euid=0`,
  `/tmp/poc_item_write` = 57 bytes, mode 0755, owner root; kernel console line
  `B02-26 POC: package script executed as uid=0`.

![image](image/4_emulation.png)

- **Observed, negative control (`poc/emu/evidence/runA_stale_crc/`):** the same package with the vendor CRC left
  in the header is refused (`File checksum invalid, compute crc checksum is 0x5b389718, while it is
  0x5590d2c4 in file header`); upgradeV is not entered and no script runs. The daemon still reboots the device.

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| only magic + key-less CRC-32 gate the package | forged CRC accepted, stale CRC rejected |
| `extended_script.sh` from the package runs as root | uid 0 marker file + console line |
| `item.path` unchecked for type `bin` | 57 bytes written to `/tmp/poc_item_write` |
| hard-coded `dahua`/`dahua` on TCP/3800 | wrong password refused, `dahua`/`dahua` accepted |
| kernel item path is whitelisted | a `kernel` item with another path got `unknow path` |

## References
- Firmware URL: https://ftp.asm.cz/Dahua/kamerove_systemy/Firmware/DH-NVR608-32-4KS2/527016_DH_NVR6XX-4KS2_Eng_StartUp_12Language_V3.210.0000.0.R.20170711.bin
- Firmware ID: B02-26
- Tools and evidence: `poc/unpack.py`, `poc/forge.py`, `poc/emu/*.py|sh`, `poc/emu/evidence/`.
