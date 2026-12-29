# D-Link DIR-842S (RTL8197G) — Firmware "signature" is MD5 with a hard-coded key, so any firmware image can be forged

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-321 (Use of Hard-coded Cryptographic Key); also CWE-328 (Use of Weak Hash), CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:N/AC:L/PR:L/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `2022.02.15-19.17_DIR_842S_RT8197G_4.0.1_release.bin` (version 4.0.1, build 2022-02-15, 8,982,567 bytes) |
| SHA-256 | `c544a901d472fcdd74a8dd77fc84385673d52e4898a622e290568f4872e65515` |
| Vendor | D-Link (D-Link Russia build, `VENDOR: D-Link Russia` in `/VERSION`) |
| Firmware ID | B12-04 |
| Report date | 2026-12-28 |

## Summary

The DIR-842S update chain authenticates a firmware image with `MD5(key || image)`, where `key` is a 16-byte value hard-coded as a plaintext hex string in `usr/lib/libglobal.so` of the publicly downloadable firmware. Because the key is public and the construction is a keyed MD5, anyone can compute a valid "signature" for an arbitrary image, so the check provides no image authentication. According to the update-chain analysis, all update entry points (web upload, TR-069 `Download`, the `dmsc` CLI and the scheduled autoupdate) converge on this single check before the image is written to flash. The check is enforced — a modified image carrying the old digest is rejected — but a re-signed modified image is accepted. This was confirmed by running the vendor's own verification function inside a full-system QEMU boot of the device rootfs.

## Vulnerability Details

### Update chain

| Component | Path | Role |
|---|---|---|
| Web UI | `usr/sbin/anweb` | `POST /fwupload`, then `GET /fwupgrade?action=upgrade&transaction_id=...` |
| TR-069 | `sbin/tr069` | ACS `Download` → `/tmp/firmware_image` → JSON-RPC `Download` |
| CLI | `usr/bin/dmsc` | `dmsc upgrade <path_to_firmware>` |
| Autoupdate | `usr/lib/libglobal.so`, `d_firmware_autoupdate_check` (0x2e344) | fetches `%s/dislocation` and `%s/%s/%s.des` |
| RPC handler | `usr/lib/libglobal.so`, `update_firmware` (`jrpc_srv/rpc/rpc_download.c`, 0x45900) | calls the verifier, then the flasher |
| Verifier | `usr/lib/libglobal.so`, `d_firmware_open` (0x2f19c) | size, magic/version, "signature", chunk table |
| Flasher | `usr/bin/fw_upgrade` | `fw_upgrade -f <firmware> -l <layout>`: writes the MTD partitions, then `reboot()` |

### The "signature"

`d_firmware_open()` mmaps the image and, at 0x2f4f8–0x2f5c0, computes

```
digest = MD5( hex2bin("bceef35b76dc4721bcce04d6d735b8b9") || image[0 : size-20] )
```

and compares it with `image[size-20 : size-4]` using `memcmp`. The last four bytes of the image are the trailer `00 c0 ff ee` (version byte `0x00`, magic `0xC0FFEE` after byte swap). The key string is at `.rodata` offset 0x94e7c of `libglobal.so` and is converted to 16 bytes by `d_hex_hex2bin` (0x35dac). The same hex string also occurs in `usr/lib/libdlink_modules.so` as the device-description field `uuid=bceef35b76dc4721bcce04d6d735b8b9`, i.e. the "key" is a public product identifier.

![image](image/1.png)

The official image matches this construction byte for byte: `MD5(key || image[:-20]) = a6b9ab5a20f360ec021d7613c597d852`.

There is no asymmetric verification anywhere in the chain: `libglobal.so` imports no signature-verification function (no `RSA_verify`, `EVP_Verify*` or `EVP_DigestVerify*`; its only digest primitives are `md5_init`, `md5_append` and `md5_finish`), and the flasher `fw_upgrade` links only `libmtd.so` and `libc.so.0`. The digest covers the same file that is later written to flash (the path is stored in the context at 0x2f414 and handed to `d_firmware_update_from_file`, 0x2f6b0), so there is no "verify one object, write another" mismatch — the problem is that the check itself can be passed by anyone.

### Enforcement and the flashing path

`update_firmware()` calls `d_firmware_open()` at 0x462e4. A zero return branches to 0x4677c (error response for `update_firmware`, `rpc_download.c:464`, code 20002) and never reaches `d_firmware_update_from_file` (0x46754), so only an image that passed the check is flashed.

![image](image/2.png)

### Transport

`d_firmware_autoupdate_check()` prefixes the configured update server with `http://` when the URL has no scheme (0x2e3c4). The manifest fields `FirmwareURL`, `FirmwareVersion` and `FirmwareMD5` are fetched over the same channel; `FirmwareMD5` is not an independent integrity check.

![image](image/3.png)

### Attacker model

- **Authenticated client** (the scored case): a web administrator, an ACS with valid TR-069 credentials, or a user with a CLI shell can install arbitrary firmware. The signature check is the control that is supposed to restrict flashing to vendor images, and it does not hold.
- **On-path network attacker**: if the scheduled autoupdate is enabled and its server URL has no scheme (or is `http://`), the manifest and image are fetched over plain HTTP and a forged image can be substituted without any credentials. The factory default of `Device.Services.Autoupdate.Enable` could not be determined from the firmware image, because the default configuration is stored in a flash partition that is not part of the image.

## Proof of Concept

`poc/forge_firmware.py` re-signs any image of this format with the public key. It was run on the official image:

1. `--verify` reproduces the official digest `a6b9ab5a20f360ec021d7613c597d852`.
2. 17 bytes inside the SquashFS rootfs payload (file offset 0x380000) are overwritten with `PWNED-BY-CVE-POC!`.
3. The digest is recomputed with the public key and stored at `image[-20:-4]` → `forged.bin` (33 bytes differ from the official image).
4. The same modification without re-signing → `tampered.bin` (fails the check).

![image](image/4.png)

## Emulation Verification

- **Level**: full-system QEMU. The unmodified DIR-842S rootfs (SquashFS at file offset 0x280000 of the firmware) is booted with `qemu-system-mipsel -M malta -cpu 24Kf -m 256` and the Debian 4.19 Malta kernel through the IotAgentQemu harness (`MicroVmSubstrate`); arch `mipsel`, libc uClibc, boot ≈ 9 s.
- **What runs**: `poc/fwverify_shim.c` is a freestanding `LD_PRELOAD` shim (no libc) that is preloaded into the vendor CLI `/usr/bin/dmsc`. It calls the vendor's `d_arch_init("libarch.so")` — the call `/sbin/init` makes — and then the vendor's `d_firmware_open()` on one image and prints the return value:

  ```
  cp /_emu/<image>.bin /tmp/fw_test.bin
  echo /tmp/fw_test.bin > /tmp/fwverify_target
  LD_PRELOAD=/_emu/fwverify_shim.so /usr/bin/dmsc
  ```

- **Observed** (the `firmware_check_signature` lines are the vendor's own log output):

  | Image | Vendor log | `d_firmware_open()` |
  |---|---|---|
  | `official.bin` (untouched) | `Signature OK!` | 1 — accepted |
  | `tampered.bin` (modified, old digest) | `Wrong signature!` | 0 — rejected |
  | `forged.bin` (modified, re-signed) | `Signature OK!` | 1 — accepted |

- **Emulation accommodation**: `d_mtd_get_size()` is interposed to return 16 MiB because the emulated Malta board has no MTD flash. It is only the "does the image fit the partition" gate. A control run without the stub shows `firmware_check_size: mtdsize <= 0` and the image rejected before the signature check. All signature-related code is the unmodified vendor library.
- **Not covered**: the MTD write itself (no flash in the guest) and the web / TR-069 front ends (`deuteron`/dmsd aborts at start-up in the emulated environment because its default configuration lives in a flash partition).

![image](image/5_emulation.png)

The full captured output is in `poc/emu_output.txt`.

## Impact

An attacker who can submit a firmware image — with valid credentials, or without any credentials when the plain-HTTP autoupdate is active — can have an arbitrary kernel, root filesystem and bootloader written to flash and executed as root on every boot. The compromise is persistent, survives a configuration reset, and is difficult to detect or remove. A deliberately corrupted image can also render the device unbootable.

## Suggested Remediation

1. Replace the keyed MD5 with asymmetric signature verification (for example Ed25519 or RSA-2048+ with SHA-256) over the whole image, with the public key in read-only storage; verify before any part of the image is written, ideally in the bootloader as well.
2. Add an anti-rollback counter covered by the signature, so older signed images cannot be replayed.
3. Serve the autoupdate manifest and image over HTTPS with certificate pinning, and remove the hard-coded key string from the firmware.

## Verification notes

Re-verified against the firmware file (SHA-256 as above) and its unpacked rootfs:

- key string at `libglobal.so` `.rodata` 0x94e7c; signature check at 0x2f4f8–0x2f5c0; official digest reproduced;
- caller-side failure branch (0x462f0 → 0x4677c) and flashing call (0x46754); `fw_upgrade` dependencies; `http://` prefix at 0x2e3c4;
- the `SkipVerification` request parameter is parsed (0x45d4c) and stored in the context, but the only read of that field is in an unrelated function (0x77178); it does not disable the check in this build.

Differences from the earlier analysis report (`analysis_batch_12/runs/B12-04/report.md`):

1. The hex-string-to-bytes helper is `d_hex_hex2bin` (0x35dac), not `md5_from_strn`.
2. `libglobal.so` does link `libssl.so.1.0.0` and `libcrypto.so.1.0.0` (the earlier report said it links only `libmd5-rfc.so`); it imports no signature-verification symbol, so the conclusion is unchanged.
3. The failure path does not log `Authentication/authorization failure`: it returns error code 20002 through `rpc_download.c:464`; that string is `d_error_str(10001)`.
4. The key string also occurs in `libdlink_modules.so` as the device-description `uuid=` field.
5. `/tmp/fw_upgrade_layout` is written by the chunk-table parser before the signature check (seen in emulation even for rejected images), not only after a successful check.
6. The earlier report had no dynamic evidence; the emulation above is new.

Not re-verified: the absence of a version / anti-rollback gate in `update_firmware` (GOT scan in the earlier report), the front-end details of the web, TR-069 and CLI entry points, and the bootloader.

## References

- Firmware URL: https://ftp.dlink.ru/pub/Router/DIR-842/Firmware/2022.02.15-19.17_DIR_842S_RT8197G_4.0.1_release.bin
- Firmware ID: B12-04
- CWE-321: https://cwe.mitre.org/data/definitions/321.html
- CWE-347: https://cwe.mitre.org/data/definitions/347.html
