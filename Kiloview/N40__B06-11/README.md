# Kiloview N40 — Keyless firmware "signature" and hard-coded API token let an unauthenticated attacker forge an update image that runs as root

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); CWE-798 (Use of Hard-coded Credentials); CWE-94 (Improper Control of Generation of Code) |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | firmware-N40-kiloview-3.10.0012.0315-20261109.bin (version 3.10.0012.0315, build "Mon Nov  9 15:53:29 CST 2026") |
| SHA-256 | 62897d75fbed21e685565f5c382f82a3dc7efcac876d62f67d5eef81b5887468 |
| Vendor | Kiloview |
| Product | N40 (NDI video encoder, Xilinx Zynq-7000, ARMv7) |
| Firmware ID | B06-11 |
| Report date | 2026-12-28 |

## Summary

The firmware update chain of the Kiloview N40 (web API -> update partition -> initramfs `process-firmware`)
protects update images with a "signature" that is not a signature: `SIGN` is a keyless MD5 chain whose only
"secret" is the fixed string `KiloViewFirmWare`, compiled into the updater that ships inside every image, and
the payload is merely XORed with a 256-byte keystream that any vendor image reveals. Independently, the web API
accepts a session token computed from a hard-coded constant and the device serial number, and `process-firmware`
`source`s the image header as a shell script before it performs any check. An attacker on the network who knows
the device serial (it is the device hostname) can therefore build an image offline, upload it without logging in,
and have the device execute its `update.sh` as root on the next boot. The complete chain was reproduced in QEMU
with the vendor's unmodified kernel, initramfs, rootfs and web server.

## Vulnerability Details

### Image layout

The file starts with a 370-byte plaintext header (15 lines, `#>>BEGIN-FIRMWARE-CHECK<<` ... `#>>END-FIRMWARE-CHECK<<`)
carrying `PRODUCT`, `OEM`, `VERSION`, `CHA`, `SIGN` and `CHECKSUM`, followed by a 133,601,280-byte payload. The payload
is a `ustar` archive (`rootfs.tar.gz`, `rootfs.checksum`, `boot.tar.gz`, `boot.checksum`, `update.sh`) XORed with a
256-byte periodic keystream; the archive's zero padding exposes the keystream verbatim (three identical 256-byte
blocks at payload offset 0x7F66ED3), and `CHA` is printed in the clear in every header. `boot.tar.gz` holds
`rootfs.cpio.gz.u-boot` (u-boot legacy image `kiloview-initramfs`), whose initramfs contains the real updater:
`/init` (453 lines), `/usr/bin/process-firmware` (228-line shell script) and `/usr/bin/kilofirm` (10,200-byte ARM
EABI5 PIE, stripped, linked only against `libc.so.6`). On boot `/init` -> `do_web_update()` -> `do_update()` (init:80-146)
hands every file on the update partition to `process-firmware` (init:121) and reboots when it returns 3 (init:354-358).

### 1. The "signature" is a keyless MD5 chain (CWE-347)

`process-firmware` enforces exactly one integrity gate (lines 175-177): it pipes the payload through
`kilofirm --match="$KILOFIRM" --sign` and compares the result with the header's `SIGN`; on mismatch the image is
deleted and the script exits 1. `kilofirm` contains an MD5 implementation (IV `0x67452301/0xefcdab89/0x98badcfe/0x10325476`
loaded by `movw/movt` at `0x8d6`-`0x8f8`, sine table in `.data` at `0x12058`) and no asymmetric cryptography. Its
digest is `d = "KiloViewFirmWare"; for each 0x20000-byte chunk c: d = MD5(d || c)` — 1020 chunks for this image — and
reproduces the vendor's `SIGN` `3f78da1b58276b0c7d0440f5b8ae07fb` exactly. There is no private key and no device-side
secret: the "signer" is a public program inside the image, so anybody can sign anything. The header's `CHECKSUM`
is a plain `md5(payload)` that `process-firmware` never reads.

![image](image/2.png)

![image](image/3_emulation.png)

### 2. The header is executed as shell before any check (CWE-94)

Lines 90-91 of `process-firmware` write the first `$check_line` lines of the image to `/tmp/.firmware_header` and
`source` it. Everything up to the `END` marker is therefore executed by the root shell that runs the updater, before
the non-empty test (line 97) and long before the signature check (line 175). `PRODUCT`, `OEM`, `VERSION`,
`HW_VER_REQ` and `SW_VER_REQ` are only logged (lines 94-95), so there is no anti-rollback protection either.

![image](image/1.png)

### 3. The payload "encryption" provides no confidentiality or authenticity

`kilofirm --cha="$CHA"` XORs the payload with the 256-byte periodic keystream. `CHA` is public and the keystream is
recovered from the image itself, so a forged payload can be encrypted for the same `CHA` (under qemu-arm the vendor
`kilofirm --cha` decrypts the forged payload back to the attacker's tar, while a wrong `CHA` yields garbage).

### 4. The web API accepts a hard-coded token, so no login is needed (CWE-798)

`access.lua:30-35` guards every non-public API with `check_session()` (`api_users.lua:107-134`), which first calls
`utils.verify_token()` (`api_utils.lua:35-60`): a request carrying `Klnk-Auth-Nonce: n` and
`Klnk-Auth-Token: md5(<serial> .. "vVYra34TX91jCT4Hknh1ttGuXvuDI25G" .. n)` is a valid session (lines 9, 53). The
nonce is chosen by the client and the serial is not secret: `/etc/init.d/hostname:8-11` names the device
`N40-<serial>`. `POST /api/v1/firmware/upgrade` (`api_firmware.lua:219-244`) then calls `ProcessFirmware` (line 232,
`sysctrl_base.lua:23-40`), which hands the file to `upgradeProc.lua:14-25` — a regex match of the header's
`PRODUCT`/`OEM` against `/boot/*` and a copy to the update partition — and reboots the device (line 240).

### 5. The inner integrity checks are MD5 and fail open

The image's own `update.sh` re-checks its parts with `md5sum` against `.checksum` files from the same
(attacker-supplied) archive, and treats a missing `.checksum` as a warning only (`verify_update_file`, lines
273-318: `upd_warn "... without checksum!"` at 284/299/314, then the part is installed; line 315 even assigns the
extra part to `HAS_BOOT`). It then extracts the archives over the mounted partitions and runs
`flashcp -v BOOT.BIN /dev/mtd0` (line 1201).

## Proof of Concept

`poc/forge_firmware.py` (Python standard library only) performs the whole forgery offline:

```
$ python3 -I poc/forge_firmware.py firmware-N40-kiloview-3.10.0012.0315-20261109.bin ./out
c_forged.bin                10610 bytes  SIGN=d0435a5cfceb41cee4373b6a41347b94
a_wrong_sign.bin            10610 bytes  SIGN=00000000000000000000000000000000
b_header_injection.bin      10781 bytes  SIGN=00000000000000000000000000000000
payload_sha256 63a32fff881a8d5681aa4b0303bedfdc2fc8485f28651aa7a0c4d03617d5a300
forged SIGN = kilo_sign(payload) = d0435a5cfceb41cee4373b6a41347b94
```

It recovers the keystream from the original image, builds a tar holding a harmless marker `update.sh`, XORs it and
computes `SIGN` with the MD5 chain above. The marker script only prints to `/dev/console` and touches
`/tmp/FORGED_FIRMWARE_EXECUTED`; nothing was sent to any real device. The two other files are controls: the same
payload with `SIGN` zeroed, and the same with one extra shell line inside the header.

## Emulation Verification

Dynamic confirmation was done in QEMU 10.2.1 on the audit host; nothing ran on real hardware.

**Level 1 — full-system QEMU, end to end with unmodified vendor code.** The emulated device is
`qemu-system-arm -M xilinx-zynq-a9 -m 1G` running the vendor kernel (`uImage`, Linux 5.4.0-xilinx-v2020.1) and device
tree with the vendor initramfs, plus an emulated eMMC (p1 boot / p2 the vendor rootfs / p3 data / p4 update) built from
the image (`poc/build_e2e_disk.py`, `poc/e2e_boot.sh`). One 6-line shim `/emu-init` was added to the initramfs: QEMU
reports the "recovery button" GPIO as pressed, the shim forces it to idle and then `exec`s the unmodified vendor
`/init`. The vendor rootfs boots to the vendor `openresty/1.21.4.1` web server (2-3.5 minutes under TCG).
`GET /api/v1/firmware/get` reports `softwareVersion 3.10.0012.0315`.

**Web path** (`poc/e2e_web_poc.sh`, log `poc/e2e_web_poc.log`):

1. Upload without any token: `{"result":"error","msg":"Invalid token"}` — a session is required.
2. `Klnk-Auth-Token = md5(serial + fixed string + nonce)` computed on the host: `GET /api/v1/users/get` answers
   `{"result":"ok"}` — a session without login.
3. `admin` / `admin` also logs in (factory default, `usr/local/bin/users_config.lua:39`).
4. Upload of `c_forged.bin` with the token of step 2 (no credentials at all): `{"result":"ok"}`; the device then
   reboots by itself (`Rebooting... reboot: Restarting system`).

![image](image/4_emulation.png)

On the next boot the unmodified vendor `/init` processes the uploaded file (`poc/e2e_update_boot_console.log`):
`Found 1 regular file(s) to process in /media/sd-mmcblk0p4` -> `[1/1] Processing: c_forged.bin` ->
`[FORGED-UPDATE.SH] attacker-supplied update.sh is running as root (uid=0)` -> `process-firmware 'c_forged.bin'
returned 3` -> `do_update rc=3: reboot required` -> `reboot: Restarting system`.

**Update partition with three files** (`poc/e2e_put_update_files.py`, log `poc/e2e_direct_boot_console.log`): with
the control, the header-injection sample and the forged image placed on p4, the same vendor flow shows the gate is
real, that the injection needs no valid signature, and that the forged image passes:

![image](image/5_emulation.png)

The `process-firmware` logs that the vendor `/init` wrote to the emulated log partition were extracted afterwards
(`poc/e2e_device_logs/`): `sign check: expect '0000…', got 'd0435a5c…'` / `sign check FAILED` for both controls,
and `sign check: expect 'd0435a5c…', got 'd0435a5c…'` / `decrypt and extract OK` / `found update.sh, running it` /
`update.sh executed successfully, update DONE` / `REBOOT_REQ=yes -> exit 3` for `c_forged.bin`.

**Level 2 — qemu-user** (image 3, `poc/kilofirm_evidence.log`): the vendor `kilofirm` run with
`qemu-arm -L <initramfs>` reproduces the original `SIGN` from the original payload, returns the value carried by the
forged header for the forged payload, and decrypts the forged payload back to the attacker's tar.

**Limits.** QEMU has no FPGA (`fpga_manager ... Timeout waiting for PCFG_INIT`) and no NAND `mtd0`, so the final
`flashcp`/partition writes of a real update.sh were not exercised; the marker `update.sh` deliberately writes nothing.
How a remote attacker learns the serial (LAN hostname/mDNS/NDI discovery) was not verified; only that it is the
hostname. A generic rootfs harness (`emu_boot_probe.py`) did not bring up this web server (BootFail in an earlier run).

## Impact

An unauthenticated network attacker who knows the device serial — or anyone with the factory default
`admin`/`admin` password — obtains arbitrary code execution as root in the initramfs, before the real rootfs is
mounted. The forged `update.sh` can overwrite the rootfs and boot partitions and flash the bootloader, giving a
persistent implant, credential theft and full control of the video encoder, or permanent denial of service
(bricking). Because no version is compared, an old image can be replayed to downgrade the device.

## Suggested Remediation

1. Replace the MD5 chain with a real asymmetric signature (Ed25519 or RSA-PSS) verified in the initramfs against a
   public key that is not part of the update image; reject anything unsigned or badly signed.
2. Parse the header as data: never `source` (or otherwise execute) content from the image.
3. Remove the hard-coded token secret (use per-device random secrets or proper login sessions), force a password
   change from the factory default, make the `.checksum` checks fail closed, add anti-rollback, and fetch updates
   over TLS with certificate validation.

## Verification notes

Everything above was re-derived from the firmware file (read-only) with independent scripts: header fields and size;
`md5(payload) == CHECKSUM`; keystream recovery and full decryption (tar members and their MD5s match the `.checksum`
files); every quoted line number in `process-firmware`, `/init`, `update.sh` and the web Lua files; the offline MD5
chain reproducing `SIGN`; and the emulation runs. Differences from the earlier internal analysis
(`analysis_batch_06/runs/B06-11/report.md`) and from the interrupted earlier draft of this report:

- `--sign` is now reproduced offline as the MD5 chain above and confirmed with the vendor binary; the earlier report
  only showed that the vendor tool can recompute it.
- The earlier report says `process-firmware` compares `PRODUCT`/`OEM`/`ALLOW_OEM`. It compares none of them (only an
  emptiness test, line 97); that comparison exists only in the web-side `upgradeProc.lua:24`.
- `rootfs.tar.gz` has 18,382 tar entries in total: 16,048 regular files, 23 hard links, 973 symlinks and 1,338
  directories.
- The live web API is reached as `/api/v1/<module>/<method>` (or `/api/<module>/<method>.json`); the earlier
  reports quote `/api/firmware/upgrade`, which the device answers with the web UI's index page.
- The earlier report suspected, but did not test, that requests without a session may pass. Tested on the emulated
  device: a plain upload is refused (`Invalid token`), but the hard-coded `Klnk-Auth-Token` scheme grants a session
  without credentials. The score is therefore PR:N (the earlier draft of this report used PR:L / 8.8, and its web
  statements were static only).
- The forged `SIGN` (`d0435a5c...`) differs from the earlier report's (`ac548987...`) only because the payload differs.
  The earlier draft's emulation (a harness calling the vendor `do_update()`) is superseded by the full boot above.

## References

- Firmware URL: https://firmware.kiloview.com/d/Kiloview/N40/firmware-N40-kiloview-3.10.0012.0315-20261109.bin
- Firmware ID: B06-11
- PoC, logs and reproduction steps: `poc/` (see `poc/README.md`)
