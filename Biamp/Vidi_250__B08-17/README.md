# Biamp Vidi 250 — Unauthenticated firmware update with no signature verification (KS protocol data over USB HID, control frames over USB HID or UART)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); CWE-306 (Missing Authentication for Critical Function) |
| CVSS 3.1 | 6.8 `CVSS:3.1/AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `biamp_fw_vidi-250_conferencing_camera_v1-4-0_feb24.bin` (v1.4.0, software `V100-20240123-164422`) |
| SHA-256 | `bba0acd4efa29fab2fed0940031bbf54ccd9d5715bcbe2e71d0d27302ab686e9` |
| Vendor | Biamp (camera platform: SigmaStar Infinity6E / SSD2xx, product code `KU19080`) |
| Firmware ID | B08-17 |
| Report date | 2026-12-29 |

## Summary

The camera application `/customer/ipcamera` of the Biamp Vidi 250 accepts firmware images through its proprietary
"KSProtocal" control protocol without any login, password or token, and installs them into the SPI-NOR flash
(`/dev/mtd0` … `/dev/mtd5`) after checking only a key-less 16-bit additive checksum per sub-image. No cryptographic
signature is verified anywhere on the path: firmware image bytes are uploaded through raw USB HID `BB 00` reports
(`/dev/hidg0`), while the unauthenticated KS upgrade control frames (`0x22/0x00`, `0x22/0x02`) are accepted over
either USB HID or the 115200-baud control UART (`/dev/ttyS3`, which cannot carry image data on its own).
Consequently, any host attached to the camera's USB HID interface can flash an arbitrary image, including a
replaced bootloader, kernel or root file system. The chain was confirmed dynamically in QEMU with
the unmodified vendor application: a forged 2404-byte container built from scratch was accepted, its checksum
verified, and the bootloader partition write was attempted.

## Vulnerability Details

**Update container (upgrade package format).** The distributed `.bin` is itself the device format: a 0x30-byte header
(`"OPSE"`, u32 `swver`, `model[32]` = `KU19080`, u16 `type`=1, u16 `num`=5) followed by `num` records of
`{u32 idx; u32 size; char name[40]; u8 data[size]; u32 checksum}` (`uImage`, `rootfs`, `miservice`, `customer`, `u-boot`).
The checksum routine at `0x199b50` sums little-endian 16-bit words, folds the carries and inverts the result; it is
verified by `0x199bc8` against the 4 bytes stored after each sub-image. It has no key.

**Entry points (no authentication).** `KSProtocalParse` (`/customer/ipcamera` `0x1292d8`) validates only the frame magic
`AA BB CC` / `AB BB CC` and an 8-bit byte sum at offset 0x3f of the fixed 64-byte frame, then looks up `(type, cmd)` in a
92-entry table at `0x5e0e80` and calls the handler. `KSProtocalParse` has exactly two callers, both local interfaces of
the camera: the control-UART thread (`KSDspInit 0x10e330` → `KSUartInit("/dev/ttyS3", 115200) 0x123d7c` → thread
`0x10e0e4` → `0x10e092`) and the USB HID report loop (`HID_Start 0x194a9c` → `open("/dev/hidg0", O_RDWR|O_NONBLOCK)`
→ `HIDPrintData 0x1948fc`). No credential, session or pairing state is consulted on either path.

![image](image/1.png)

**Upgrade commands.** Table entry `type 0x22 / cmd 0x00` → `UpgradeGetFileSizeCommandHandle 0x129f20`: takes a 4-byte
big-endian size from the frame, prints `recv buf_size=%ld` and allocates the RAM buffer with `KSMalloc(size)`. The image
bytes are then appended by `UpgradeSaveData 0x129e0e` from raw HID reports `BB 00 <data>` (it only keeps an 8-bit sum).
Table entry `type 0x22 / cmd 0x02` → `UpgradeGetFileCompleteCommandHandle 0x12a03c`: compares that sum byte with the
frame payload and calls `DEVManagerUpgrade(buf, size)` (`0xfeea4`) straight away.

![image](image/2.png)

**Flash routine.** `DEVManagerUpgrade` hands the buffer to the upgrade thread (`0xfebd0` loop), which runs
`CheckUpgradeHead 0xfd6a0` (magic `OPSE`, `type` 1–2, `num` ≠ 0, model / `softPartVer` comparison) and then
`UpgradeStart 0x19a154`. For every sub-image `UpgradeStart` prints `img:%d %s`, runs the additive checksum check
(`0x199bc8`, abort with −4 on mismatch) and calls `KSDeviceWrite(name, 0, data, size)` (`0x112844`), which maps the
attacker-chosen `name` to a partition and writes the bytes raw to `/dev/mtdN` (erase + `write()`). Afterwards the
environment is erased and the device reboots. A scan of every direct Thumb `BL`/`BLX` call site found none that targets any of the 22
`RSA_*`/`EVP_*`/`DSA_*`/`ECDSA_*` verification entry points exported by the statically linked OpenSSL (indirect calls
through `EVP_PKEY_CTX` are not excluded by that scan); no signature is verified on the update path.

![image](image/3.png)

**Related weaknesses in the same firmware** (context, not part of the CVSS vector): `CheckUpgradeHead` overwrites the
device model string and rewrites the `factory` partition when the image names another model (`0xfd7f4`–`0xfd826`), and
there is no anti-downgrade check for whole-image packages. `/etc/init.d/rcS` starts `telnetd -l sh` (line 15) and
`busybox telnetd&` (line 27), i.e. a password-less root shell, and `/etc/passwd` keeps a legacy DES hash for `root`.
The web-UI default account is `admin` / `123456` (`0x50226c` / `0x502274`, `KSUserManagerDefaultAdmin 0xf92f1`).

## Proof of Concept

Tools are in `poc/` (`unpack.sh`, `opse.py`, `ks_poc.py`, `run_emu.py`, `lab_start.sh`; see `poc/README.md`).

1. Unpack the vendor container and forge a new one. `opse.py build` constructs a minimal 0x30-byte `OPSE` header (`swver=100`, `model="KU19080"`, `type=1`, `num=1`); the only
   integrity field is the additive checksum recomputed by `opse.py` (`poc/sample_forged_image.bin`, SHA-256
   `f2db22d79d58a1eac52e76c314d95e1f9d8807d4a76f542f9177cd87fe474a61`).
   ```sh
   bash poc/unpack.sh biamp_fw_vidi-250_conferencing_camera_v1-4-0_feb24.bin _work/fw
   python3 poc/opse.py build forged.bin u-boot payload.bin      # sub-image "u-boot" -> /dev/mtd0
   python3 poc/opse.py verify biamp_fw_vidi-250_conferencing_camera_v1-4-0_feb24.bin   # recompute vendor checksums
   ```
2. Send the three protocol steps to the camera — no login is ever sent:
   ```sh
   python3 poc/ks_poc.py --ks <uart.sock> --hid <hid.sock> --image forged.bin --log poc.log
   #   22/00  payload = BE32 size            -> device: "recv buf_size=2550", reply 22/01 status 00
   #   HID    "BB 00" + image (512-byte reports)
   #   22/02  payload = 8-bit sum of image   -> device: "->start to update!", reply 22/03 status 00
   ```
3. On hardware the sub-image is then written to `/dev/mtd0` (bootloader) and the device reboots (from the static
   code path; the emulator has no MTD device, so the run ends at the `open()` of the partition).

## Emulation Verification

- **Level:** full-system QEMU (`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -accel tcg`, `armhf`), vendor
  partitions `rootfs`→`/`, `miservice`→`/config`, `customer`→`/customer` packed unchanged into an initramfs, Debian
  `vmlinuz-6.1.0-50-armmp` kernel, unmodified `/sbin/init` → `rcS` → `demo.sh` → `/customer/ipcamera`.
- **Command:** `~/.conda/envs/iotverify/bin/python poc/run_emu.py --work <dir with rootfs/ miservice/ customer/>
  --out <run_dir> --image forged.bin --boot-wait 45` (full QEMU command line: `emulation_evidence/poc_run/qemu_command.txt`).
- **Lab hook (hardware only, no vendor file touched):** QEMU has no SigmaStar UART / USB gadget controller, so
  `/lab/start` links the two nodes the application opens to two PCI 16550 ports driven from the host:
  `/dev/ttyS3` → control UART, `/dev/hidg0` → HID gadget. The application logs `uart init success,baudrate=115200`.
- **Observed (real capture):**

![image](image/4_emulation.png)

The device answered `GetSoftVer` (`V100-20240123-164422`) and both upgrade commands with status `00` without any
credential. Before the final frame, the upgrade state struct of `ipcamera` (`0x660158`) showed
size = bytes received = `0x9f6` (2550) and sum byte `0x44` — the forged image was completely in the camera's RAM buffer:

![image](image/5_emulation.png)

- **Static vs. dynamic:**

| Static claim | Dynamic result |
|---|---|
| Frames need only magic + byte sum, no authentication | `GetSoftVer`, `22/00`, `22/02` all answered with status `00`; no login sent |
| `22/02` → `DEVManagerUpgrade(buf, size)` | `->start to update!` / `DEVManagerUpgrade ret=0` |
| `CheckUpgradeHead` accepts forged `OPSE` header | `img part name u-boot` / `upgrade start` |
| Only an additive checksum is verified | after printing `img:2304 u-boot` (`0x199fa4`), `0x199bc8` (`0x199ffa`) accepted checksum `0xffff0bbd` without aborting (`-4`) and proceeded into `KSDeviceWrite` (`open("/dev/mtd0")`) |
| Verified data is written raw to the named partition | `Could not open mtd device: /dev/mtd0` → write attempted on the bootloader partition |
| Wrong transport sum is rejected | earlier run with a wrong sum byte: `->checksum error`, status `ff` |

- **Not verified / limitations:** the emulator has no MTD device, so the run stops at `open("/dev/mtd0")`
  (`upgrade failed`, return −5); the actual flash programming and reboot were not exercised. The vendor kernel modules
  (4.9.84) cannot be loaded by the 6.1 kernel, so the video pipeline is absent. On real USB one HID report equals one
  `read()`; in the emulator this framing is reproduced with tty lines. The HTTP CGI path (`/cgi/upgrade/start` →
  `HttpCgiOtaUpgrade 0x10f4a0` → `DEVManagerUpgrade`) exists in the binary but its server did not start in the emulator
  and was not tested.

## Impact

An attacker with access to the camera's USB HID interface (optionally issuing the `0x22/0x00` and `0x22/0x02`
control frames over `/dev/ttyS3`, though image data itself must traverse USB HID `/dev/hidg0`) — in practice the
PC the camera is plugged into, or any malicious USB host — can replace the bootloader, kernel or root file system
with persistent malware, or brick the device (`C:H/I:H/A:H`). Because the update protocol is unauthenticated, no default or leaked credential is needed; the
existing `telnetd -l sh` root shell is not required either.

## Suggested Remediation

1. Sign the upgrade container (e.g. RSA/ECDSA over a hash of the header and every sub-image) with a vendor key stored
   in OTP/secure storage, and verify the signature in `UpgradeStart` before any `KSDeviceWrite`; the second-stage
   U-Boot already contains SigmaStar `sigauth` support that could enforce it at boot.
2. Require authentication for the KS protocol upgrade commands (`0x22/0x00`, `0x22/0x02`, file operations) and bind the
   UART/HID channels to a per-device secret; remove `telnetd -l sh` from `rcS` and force a password change for
   `admin`/`123456`.
3. Reject whole-image downgrades (monotonic version counter in the header) and stop rewriting the `factory` partition
   from unauthenticated image fields; serve OTA images over HTTPS.

## Verification notes

Re-verified against the real firmware file (SHA-256 matches the queue entry); all addresses above come from a capstone
disassembly of `/customer/ipcamera` (ELF32 LE ARM EABI5 hard-float, 6,477,904 bytes) and the extracted rootfs.
Corrections to the earlier analysis (`analysis_batch_08/runs/B08-17/report.md`):

1. **Transport.** KSProtocal is not a LAN protocol in this build. `KSProtocalParse` is reached only from the control
   UART thread and the USB HID loop; in emulation the only network listeners were `telnetd :23` and `ipcamera udp 13702`.
   Consequently the attacker model is physical/USB (AV:P), not adjacent network.
2. **Command ids.** "Command id 5/6/7/8" (`0x129d10`) are `KSEventRegister` ids used for progress replies, not protocol
   commands. The wire commands are table entries `0x22/0x00` and `0x22/0x02`; image bytes travel in raw HID reports
   (`BB 00 …`, `UpgradeSaveData`), and the "file complete" frame carries an 8-bit sum of the image, not a sequence id.
3. **Other symbols.** `hiddownload` is the thread name of `UpgradeDownloadFileHandle` (`0x26/0x02`, reads a file *from*
   the device), `ImageForceUpgrade` (`0x20/0x10`) is a flag getter; neither triggers an update. The `"http"` string is at
   `0x502ca0` (`0x502cb0` is `"update"`).
4. **Checksum of the vendor image.** Re-implementing `0x199b50` over the five shipped sub-images gives values 1–21
   below the stored ones (e.g. `u-boot` `0xffffee72` vs `0xffffee73`, `customer` `0xffff357b` vs `0xffff3590`); the
   original report only checked `u-boot`. The packaging tool's exact variant was not identified, but the device-side
   routine accepted the checksum produced by this re-implementation for the forged image, which is what matters here.
5. **Not re-verified.** The U-Boot `bootcmd`/`sigauth` statements and the HTTP CGI path were taken from the original
   report (CGI handler confirmed statically at `0x10f9a0`/`0x10f4a0`, but no HTTP listener appeared in emulation).

## References

- Firmware URL: https://downloads.biamp.com/assets/docs/default-source/sw-fw/biamp_fw_vidi-250_conferencing_camera_v1-4-0_feb24.bin?sfvrsn=645f49be_12&download=true
- Firmware ID: B08-17
- Emulation evidence: `emulation_evidence/` — `README_run.md` (earlier boot attempt without the lab hook: application
  up, `udp 13702` and `telnetd :23` listening, KS UART init failed), `poc_run/` (PoC run: `console.log`, `poc.log`,
  `guest_cmd.log`, `qemu_command.txt`, `transcript.txt`) and `poc_run/final_clean_run/` (repeat with the default command).
