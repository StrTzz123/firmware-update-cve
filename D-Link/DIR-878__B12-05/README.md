# D-Link DIR-878 — Firmware "signature" is a keyed MD5 whose key is hard-coded in every shipped image

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-321 (Use of Hard-coded Cryptographic Key); CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 8.1 `CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | 2020.06.05-13.59_DIR_878_MT7621AT_4.0.1_release.bin (DIR-878, D-Link Russia, version 4.0.1, build 2020-06-05) |
| SHA-256 | 3c5235663067790af40790171093769a5d827ea1ac6c70e34f3e69ea3e26ba50 |
| Vendor | D-Link |
| Firmware ID | B12-05 |
| Report date | 2026-12-28 |

## Summary

The Russian-edition D-Link DIR-878 firmware 4.0.1 authenticates firmware images with `d_firmware_check()` in `/usr/lib/libglobal.so`. The function does not verify a digital signature: it computes `MD5(key || image[0 : len-20])` and compares the result with the 16 bytes stored at `image[len-20 : len-4]`, which are followed by the fixed magic `00 C0 FF EE`. The key is the 16-byte value decoded from the ASCII constant `722104761f554b26aa518027d91de2b0`, stored in the library's `.rodata` and therefore shipped inside every firmware image. Anyone who can download the firmware can recompute a valid trailer for an arbitrary image, so the device's only firmware-authenticity control can be forged by anybody. The check is enforced (an image with a stale digest is rejected), but it establishes no authenticity: an attacker who can deliver an image through an update channel — an on-path attacker on the cleartext-HTTP auto-update channel, an authenticated web administrator, or a compromised TR-069 ACS — can flash arbitrary firmware and obtain persistent root code execution on the router.

## Vulnerability Details

### The check

`d_firmware_check(void *image, size_t size)` is an exported function of `rootfs/usr/lib/libglobal.so` (654,188 bytes, MIPS32r2 little-endian, uClibc; SHA-256 `29143465a158dc71b133a23c716ae1fa4671b2b1d4a6137510819364d0ed3f42`) at address `0x53c84` (568 bytes). Read from the disassembly (`llvm-objdump -d`, every GOT slot resolved from the ELF dynamic section), it does the following:

1. `d_mtd_get_size()` (libmtd.so) is asked for the size of the firmware flash partition. The image is rejected when the query fails (`mtdsize <= 0`), when `size` exceeds the partition (`filesize (%zu) > mtdsize (%zu)`), or when `size < 0x80` (`Too small fw`); return value 0.
2. The last four bytes of the image, byte-swapped, must equal `0x00C0FFEE`, otherwise `Wrong magic or version`; return value 0.
3. `d_hex_hex2bin("722104761f554b26aa518027d91de2b0", key16, 16)` converts the ASCII constant at `.rodata 0x8b914` into a 16-byte key.
4. `md5_init` → `md5_append(key16, 16)` → `md5_append(image, size - 20)` → `md5_finish` → `memcmp(digest, image + size - 20, 16)`. A mismatch logs `Wrong signature!` and returns 0; a match logs `Signature OK!` and returns 2.

![image](image/1.png)

### The key is public

The constant lies at file offset `0x8b914` of `libglobal.so`, directly between the strings `Wrong magic or version` (`0x8b8fc`) and `Wrong signature!` (`0x8b938`). `libglobal.so` imports only `md5_init`, `md5_append` and `md5_finish` (from `libmd5-rfc.so`) for this purpose; none of `libglobal.so`, `libdlink_modules.so`, `/usr/bin/fw_upgrade`, `/sbin/tr069`, `/usr/bin/dmsc` or `/usr/sbin/anweb` imports any `RSA_*`, `EVP_Verify*`, `EVP_DigestVerify*`, `EVP_PKEY_verify*`, `d2i_PUBKEY`, `X509*`, `ECDSA_verify` or `ed25519` symbol, so there is no asymmetric verification anywhere in the update chain. The same constant is present in `libdlink_modules.so` and reachable through 156 paths of the rootfs (the other 154 paths are `libd_*.so` symlinks to `libglobal.so` (126) or `libdlink_modules.so` (24)).

Recomputing the trailer of the official image with the extracted key reproduces it exactly:

```
MD5(722104761f554b26aa518027d91de2b0 || image[0 : 9700268]) = a96e5b3ba7558aa9f2ae98ac6015f635
image[9700268 : 9700284] (stored digest)                     = a96e5b3ba7558aa9f2ae98ac6015f635
image[9700284 : 9700288]                                     = 00 C0 FF EE
MD5(image[0 : 9700268]) without the key                      = 89d0a440c9e0f7f88c76f3b5f522229a  (differs)
```

![image](image/2.png)

### What passing the check buys

`d_firmware_update_from_file()` (`libglobal.so 0x54118`) memory-maps the staged image, calls `d_firmware_check()` at `0x5419c` and aborts unless the return value is at least 2 (`0x541c4: sltiu $2,$19,2` / `beqz`). When the check passes it writes the chunk layout taken from the image to `/tmp/fw_upgrade_layout` and runs `/usr/bin/fw_upgrade -f <image> -l /tmp/fw_upgrade_layout` (`0x54414`); `fw_upgrade` only erases and writes the MTD partitions described by that layout and performs no verification itself. The digest covers every byte except the 20-byte trailer, so the chunk table, which drives the flash writes, is fully attacker-controlled as well. `d_firmware_check()` has exactly two call sites, `0x5419c` and `0x53f10` (in `d_firmware_dm_versions_get`, which reads the data-model version out of an image and also requires a return value of at least 2); `d_firmware_update_from_file()` has one, `0x345fc`.

![image](image/4.png)

### Update channels

Every channel converges on `d_firmware_update_from_file()` through `dmsc`/`libglobal.so`:

- **Web UI**: `POST /fwupload` and `GET /fwupgrade?action=upgrade` (`anweb`, session-authenticated). In the emulated device an unauthenticated `GET /fwupgrade?action=upgrade` was answered with `{"error": {"code": 10005, "message": "Request denied"}}`.
- **Auto update**: `d_firmware_autoupdate_check()` (`0x54bdc`) prepends `http://` to a server URL that has no scheme (`0x54c40`–`0x54c68`) and fetches `<server>/dislocation` and `<server>/<model>/<version>.des`, whose plaintext `version` and `md5sum` fields are looked up at `0x5505c` and `0x55088`. The default configuration (`/etc/dlink/dm.bin`) and the Web UI placeholder both carry `fwupdate.dlink.ru` without a scheme. An MD5 over the downloaded file is compared only when the request supplies one (the comparison at `0x324b0` returns success immediately when the request carries no MD5). Whether the periodic check is enabled by default and whether the live server is contacted over HTTP were not verified.
- **TR-069** (`/sbin/tr069`, image staged as `/tmp/firmware_image`) and the **`dmsc` command line** (`upgrade <path_to_firmware>`): taken from the batch-12 analysis, not re-verified here.

## Proof of Concept

`poc/make_images.py` needs only Python and the public key: it flips one byte of the kernel payload (offset `0x2000`), repairs the two u-boot uImage CRC32 fields so the result stays a valid uImage, and appends `MD5(key || image[0 : len-20])` plus `00 C0 FF EE`. `poc/repack.py` goes one step further and builds a complete modified firmware: it unpacks the SquashFS, replaces `/etc/motd` by a marker line, repacks with `mksquashfs -comp xz -b 524288` into the original slot size (the 125 device nodes are re-added through pseudo-file definitions), keeps the original chunk table and re-signs the trailer.

```sh
dd if=<firmware.bin> of=rootfs.sqfs bs=1 skip=1769472 count=7930780   # SquashFS at 0x1B0000
unsquashfs -d rootfs rootfs.sqfs
python3 make_images.py <firmware.bin> .      # official / tampered / forged / arbitrary
python3 repack.py <firmware.bin> .           # forged_rootfs.bin (needs mksquashfs)
```

| Image | Content | Trailer digest | Emulated device |
|---|---|---|---|
| `official.bin` | untouched official image | `a96e5b3b…` (vendor) | `Signature OK!` (2) |
| `tampered.bin` | one kernel byte flipped, uImage CRCs fixed, digest left stale | `a96e5b3b…` (stale) | `Wrong signature!` (0) |
| `forged.bin` | the same modified image, digest recomputed with the public key | `dc33d2d5…` | `Signature OK!` (2) |
| `forged_rootfs.bin` | rootfs repacked with a marker file in `/etc/motd`, re-signed | `85180fba…` | `Signature OK!` (2) |
| `arbitrary.bin` | 4,096 bytes of attacker data plus digest and magic (4,500 bytes, no uImage) | `4a67b3ec…` | `Signature OK!` (2) |

![image](image/3.png)

## Emulation Verification

**Level 1, full-system QEMU (mipsel).** The vendor rootfs extracted from this image was booted with the IotAgentQemu live harness (`FamilyLiveRuntime`; kernel `~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta`; `qemu-system-mipsel -M malta -cpu 24Kf -nographic -kernel … -initrd … -append "console=ttyS0 rdinit=/init" -nic user,model=pcnet,hostfwd=tcp:127.0.0.1:<port>-192.168.0.1:80`), driver `poc/emu_fwcheck.py` (same API as `tools/emu/emu_boot_probe.py`):

```sh
cd ~/IotAgentQemu && ~/.conda/envs/iotverify/bin/python poc/emu_fwcheck.py
# in the guest (poc/run_fwcheck.sh):
printf "/ro_verifier/official.bin\n/ro_verifier/tampered.bin\n/ro_verifier/forged.bin\n/ro_verifier/forged_rootfs.bin\n/ro_verifier/arbitrary.bin\n" > /tmp/fwcheck_files
LD_PRELOAD=/ro_verifier/fwcheck_shim.so /usr/bin/dmsc
```

The vendor's own exported `d_firmware_check()` was executed inside the guest, loaded from the unmodified `/usr/lib/libglobal.so` into a `/usr/bin/dmsc` process. The caller is a freestanding mipsel `LD_PRELOAD` harness (`poc/fwcheck_shim.c`, no libc, raw syscalls) that reads each image into memory, calls `d_firmware_check(buf, size)`, prints the return value and exits before `main()`. The vendor's log lines (`Check signature in the firmware`, `Signature OK!`, `Wrong signature!`) appeared on the guest console through `d_log` → uClibc `syslog` → `/dev/console`. The guest's MD5 sums of the five files are printed next to the results.

| Image (md5 in guest) | Vendor log | Return |
|---|---|---|
| `official.bin` (`54d9fdc0efa88adf598aae747c6286d8`) | `Signature OK!` | 2 |
| `tampered.bin` (`9672705985b1dbae52ea404c98adef38`) | `Wrong signature!` | 0 |
| `forged.bin` (`e248fd8de53f669d27c884bb7982c17e`) | `Signature OK!` | 2 |
| `forged_rootfs.bin` (`a4a72dab6de2bdc964e9174f934c559d`) | `Signature OK!` | 2 |
| `arbitrary.bin` (`379a596578896e7f23c81945c57659c0`) | `Signature OK!` | 2 |

![image](image/5_emulation.png)

The vendor web daemon `anweb` was running in the same guest (PID 130). Probes from the host to the forwarded guest port 80: `GET /` → `HTTP/1.1 303 See other`, `Location: /admin/index.html`; `GET /fwupgrade?action=upgrade` without a session → `HTTP/1.1 200 OK`, `{"error": {"code": 10005, "message": "Request denied"}}`. The harness's in-guest readiness probe reported "no TCP listener on guest port 80" (`boot_outcome` = `BootFail`), but the host-side probes were answered.

What the run shows and what it does not:

- **Shown**: on the emulated device, the vendor's own verifier accepts a modified kernel image and a repacked rootfs whose digest was recomputed with the published key, as well as a 4.5 KB file with no firmware structure at all, and rejects the identical modification with a stale digest.
- **Shimmed**: exactly one symbol, `d_mtd_get_size()`. The guest has no MTD device (`/proc/mtd` is absent), so the harness answers 16 MiB for the partition-size precondition. The magic check, key decoding, MD5 computation, `memcmp` and logging are vendor code; no vendor file was modified.
- **Not emulated**: the `dmsc` update orchestration (`dmsc` exits in the guest without its flash-backed configuration), the MTD write by `fw_upgrade`, the authenticated Web upload, and the boot of a forged image on hardware. A later chunk-table parser (`d_firmware_chunks_init` / `d_firmware_chunks_dumpf`, not executed here) would reject `arbitrary.bin`; it is not a security control, since the chunk table is inside the signed region.

## Impact

An attacker who can deliver an image through any update channel can have the router flash and boot arbitrary firmware: persistent root-level code execution, interception or modification of all traffic, use of the device as a foothold, and denial of service through a bricked or looping image. No further authenticity check was found in the components inside this image (`fw_upgrade` only writes MTD; the rootfs SquashFS and the u-boot uImage carry no signature, the uImage only CRC32 fields). The bootloader itself is not part of the image and was not examined. The cleartext-HTTP auto-update channel and the missing anti-rollback check (issues 2 and 3 of the batch-12 analysis) make delivery easier and allow downgrade to older, vulnerable firmware; they are contributing factors, not separate findings in this report.

## Suggested Remediation

1. Replace the keyed MD5 with asymmetric signature verification (for example Ed25519 or RSA-PSS) over the complete image including the chunk table, with the public key pinned in read-only storage that is not part of the update image.
2. Verify the signature again in the bootloader before activation, so that an image written through a compromised or misbehaving update path cannot be booted.
3. Serve auto-update metadata and images over HTTPS with certificate validation (the code currently forces `http://` for scheme-less URLs), and add a monotonic version counter to prevent rollback.

## Verification notes

Re-verified against the firmware file (read-only) and the rootfs extracted from it:

- Firmware SHA-256; u-boot uImage (LZMA kernel, 1,762,055 bytes at offset 0); SquashFS 4.0 (xz, 7,930,780 bytes) at `0x1B0000`; 7,602-byte trailer at `0x94038E`.
- Disassembly of `d_firmware_check` with `llvm-objdump`; all GOT slots it uses resolved from the dynamic section; all cited strings located at the cited offsets.
- Key constant at `.rodata 0x8b914`; trailer recomputation matches the official image, plain MD5 does not.
- Enforcement gate and flasher hand-off in `d_firmware_update_from_file`; call sites of both functions; absence of asymmetric-verification imports in the update-chain binaries.
- Auto-update: `http://` prefix logic at `0x54c40`–`0x54c68`, default server string in `/etc/dlink/dm.bin` and the Web UI.
- Dynamic confirmation in QEMU (above).

Differences from the batch-12 analysis report:

1. The report's table lists `d_mtd_get_size` under `0x53cc4` as "size > mtd partition size → return 0". Precisely, `0x53cc4` calls `d_mtd_get_size()` (libmtd.so) with a partition-name pointer read from `d_arch_mtd_info_base`; a return value of 0 or less gives `mtdsize <= 0`, and only then is the size comparison made.
2. The report does not mention the second call site of `d_firmware_check` in `d_firmware_dm_versions_get` (`0x53f10`).
3. The report's "50+ library files" contain the key: the constant is in two distinct files (`libglobal.so`, `libdlink_modules.so`); the other 154 paths are symlinks to `libglobal.so` (126) or `libdlink_modules.so` (24).
4. In the emulation the partition-name pointer passed to `d_mtd_get_size` is NULL in a bare `dmsc` process, because the MTD information table is filled in later by the daemon.
5. Issues 2 and 3 of the report (cleartext HTTP, no anti-rollback) and the mesh channel (`acmd` / `nb_vfy` / `libapson_nbapi`) were not re-verified beyond the points listed above.

## References

- Firmware URL: https://ftp.dlink.ru/pub/Router/DIR-878/Firmware/2020.06.05-13.59_DIR_878_MT7621AT_4.0.1_release.bin
- Firmware ID: B12-05
- CWE-321: https://cwe.mitre.org/data/definitions/321.html
- CWE-347: https://cwe.mitre.org/data/definitions/347.html
