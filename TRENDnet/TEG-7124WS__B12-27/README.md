# TRENDnet TEG-7124WS — Firmware update accepts unsigned images (CRC-32 only; the signature check is dead code)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); CWE-345 (Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | TEG-7124WS_FW_1.00.02.zip (Firmware Version 1.00.02, 06/2023; image `TEG-7124WS_v1.00.02.imag`) |
| SHA-256 | d1be3433813d88f063d89e6368a3087dfaa28a5e42b22762409c4e3e9d55cee4 |
| Vendor | TRENDnet (Senao ODM; Realtek RTL9311/931X SoC, series `TEG-RTL93xx`) |
| Firmware ID | B12-27 |
| Report date | 2026-12-28 |

## Summary

The TEG-7124WS accepts and flashes firmware images that carry no cryptographic signature. Every check the update chain performs on an uploaded or downloaded image is unkeyed: a 32-bit magic number, two CRC-32 checksums in the image header, and a `grep` for the device's own board string in a support list that is itself part of the uploaded image. The only signature-verification code in the firmware — an `nsgsig` RSA verify call in the web CGI — is never executed on this product, and the script it would call is not shipped. An attacker holding an administrator session on the web GUI (plaintext HTTP, port 8000) or CLI (`7.2` `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`, or `6.8` with `AV:A` on an isolated LAN) — or, in a separate attack scenario, an unauthenticated on-path attacker intercepting an administrator-initiated plaintext TFTP/HTTP upgrade download (`7.5` `CVSS:3.1/AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`) — can supply an arbitrary kernel and initramfs that passes validation and is staged for writing to the selected `normal` or `fallback` flash partition (`/dev/mtd5` or `/dev/mtd6`). This was confirmed by emulation: a backdoored image built only by recomputing the two CRC-32 values passed the device's own validation chain and produced the same success response as the genuine firmware.

## Vulnerability Details

### Image format

`TEG-7124WS_v1.00.02.imag` = 64-byte header + POSIX tar (`image/series_vmlinux.bix`, helper scripts, `supportlist.txt`). Header (big-endian), read from the shipped file:

| Offset | Field | Value in vendor image |
|---|---|---|
| 0x00 | magic (`SERIES_MAGIC`) | `0x09600001` |
| 0x04 | header CRC-32 | `0x8fb9c61e` = CRC32(header with this field zeroed) |
| 0x08 | build date | `0x630efe9a` (2022-08-31 14:24) |
| 0x0c | payload length | `0x013c1800` (20,715,520) |
| 0x10 | vendor string (8 bytes) | `"senao\0\0\0"` |
| 0x18 | payload CRC-32 | `0xb130867c` = CRC32(tar) |
| 0x1c | version | `0x01000200` (1.00.02) |
| 0x20 | module (12 bytes) | `"IMG-1.00.02"` |

Both checksums use the ordinary reflected CRC-32 polynomial `0xEDB88320` with initial state `0x00000000` and no final XOR (the same table as zlib, different initialisation); both were reproduced byte-exactly from the shipped image with a short Python re-implementation. A checksum that anyone can recompute provides no authenticity.

`image/series_vmlinux.bix` = 64-byte header (magic `0x93000000`, header CRC-32, payload length, load address `0x80000000`, entry `0x802c4ad0`, payload CRC-32) + LZMA stream → Linux 3.18.24 kernel + gzip initramfs (MIPS32 big-endian, uClibc).

### Web entry point: `www/cgi-bin/data.cgi`

`uhttpd` (started by `etc/rc:258` as `uhttpd -p 8000 -h /www -u /api -a b -X d`) serves the React front end; the front end uploads the image with `POST /cgi-bin/data.cgi?image_upload` (multipart field `file`) and then calls `POST /cgi-bin/data.cgi?image_check`, both with `Authorization: Bearer <JWT>` (`www/static/js/main.201bbc0d.chunk.js`).

`image_check` (function at vaddr `0x40459c`; listing in `poc/data_cgi_image_check.asm`) does the following:

1. `0x404630` `access("/tmp/Env_Info.txt")`, parse `SERIES_MAGIC`, `SERIES_NAME`, `MAGIC_NUMBER` (written at boot by `Mercury.snos`, which hard-codes `09600001` at file offset `0x23b57d8` and `TEG-RTL93xx` at `0x23b5814`).
2. `0x40475c` `strncmp(SERIES_NAME, "SCS", 3)`; `0x40476c` `bnez $v0, 0x40480c` — unless the series name starts with `SCS`, the whole signature block (`0x404794`–`0x404808`: `access("/etc/sophos/nsgsig/nsgsig-verify.sh", X_OK)` and `nsgsig-verify.sh -c /etc/sophos/nsgsig/nsgsig-verify.conf -D -i '/tmp%s'`) is skipped. This device's series name is always `TEG-RTL93xx`, and `/etc/sophos` does not exist in the rootfs, so the verify script could not run even if the branch were taken.
3. `0x4048a8` `CreateImage -g '<SERIES_MAGIC>' -d '/tmp/Firmware.img' -o /tmp/upgrade` (magic + CRC-32 only, see below), `0x404924` `grep 'magic number' /tmp/upgrade/file_info.txt`, `0x40499c` `tar -xf TEG-RTL93xx.image`, `0x4049c4` `iss_imagecheck.sh <MAGIC_NUMBER>` — the last one is `grep -i <device magic> supportlist.txt` on the *uploaded* list; its result is parsed with `strtol` (`0x40b980`) and compared with 1 at `0x404a64`, so an unsupported board is rejected, but the attacker simply ships a support list that contains the device's magic number.
4. `0x4049e8`–`0x404a1c` the version / anti-rollback check (`/bin/iss_imageversioncheck.sh`) is skipped twice over: it sits behind the same `SCS` gate, and the script is not shipped.
5. On success the CGI starts `/bin/cgi_upgrade_handle.sh` and answers `{"cgi_res":{"errCode": 0,"message":"1.00.02"}}`; the main daemon then writes `/tmp/upgrade/image/series_vmlinux.bix` to flash.

![image](image/1.png)

![image](image/2.png)

### The only integrity check: `bin/CreateImage`

`CreateImage` (not stripped) contains `check_magic_number`, `check_file_crc32`, `check_file_crc32_uboot`, `crc32`, `update_crc32`, `encapsulate`, `decapsulate` — and no signature, key or hash function beyond CRC-32. `check_file_crc32()` (vaddr `0x403840`, listing in `poc/CreateImage_check_file_crc32.asm`) accepts the image when (a) after copying the 64-byte header (`0x40399c`), `ntohl(hdr[0x00])` (`0x4039ac`) equals the `-g` magic value (`beq` at `0x4039c4`), (b) the CRC-32 of the payload equals `hdr[0x18]` (`0x403a3c`–`0x403a9c`), and (c) the CRC-32 of the 64-byte header with `hdr[0x04]` zeroed equals the stored header CRC (`0x403aec`–`0x403b28`); anything else returns an error and the `-d` handling aborts with `strerror:Invalid argument` (`main+0x870`).

![image](image/3.png)

### CLI / TFTP entry point and the flash write

`Mercury.snos` (46 MB, stripped) implements `firmware upgrade { tftp://ip-address/filename} {flash:normal | flash:fallback} image <1-2>` (string at `0x219340c`). Its upgrade task runs, in this order, `CreateImage -g '09600001' -d '/tmp/upgrade/%s' -o /tmp/upgrade 2> /dev/null` (`0x2414b9c`), `cd /tmp/upgrade; tar -xf TEG-RTL93xx.image` (`0x2414cbc`), `cd /tmp/upgrade/image;./iss_imagecheck.sh %s` (`0x2414d78`), `cd /tmp/upgrade/image;./iss_nand_imageupgrade.sh %d %s %s %s` (`0x2414e34`), and `nandwrite -p /dev/mtd5 /tmp/upgrade/image/series_vmlinux.bix` (`0x24155b0`; `mtd6`, `mtd8`, `mtd9` likewise), followed by `fw_setsys bootpartition %d` (`0x22b6300`) and `reboot`. No signature check appears anywhere on this path, and TFTP/HTTP downloads (`/bin/curl`, `tftp://`) are unauthenticated and unencrypted, so an on-path attacker can substitute the image while an administrator performs a normal upgrade.

`iss_nand_imageupgrade.sh` (shipped inside the image) is literally `flash_eraseall $2 >/dev/null 2>&1; nandwrite -p $2 ./series_vmlinux.bix >/dev/null 2>&1` — the image that passed the checks is written without being re-read or re-verified.

### Authentication boundary

`data.cgi` itself performs no authentication: `cgi_main` (`0x400428`–`0x400888`) reads the CGI environment and jumps straight to the action dispatcher (`0x400828` → `0x405338`). The gate is in `uhttpd`, a vendor build (`uhttpd_jwt`) that answers `401 Unauthorized` for `/cgi-bin/data.cgi` requests without a valid `Authorization: Bearer` token (observed in emulation). The attacker model for the web entry is therefore an authenticated administrator; the CLI/TFTP entry is reachable by the same role.

## Proof of Concept

`poc/make_forged_image.py` rebuilds the vendor image with an attacker payload and recomputes the two CRC-32 values:

```
python3 poc/make_forged_image.py TEG-7124WS_v1.00.02.imag ./forged
# kernel part 4303080 bytes, initramfs cpio 80290304 bytes at 0x41a8e8
# forged.imag 21084224 bytes sha256 bfe20ea923c9c6e411389be0f9384b596150c01a353eb78f90a58c6f990acb44
# forged_series_vmlinux.bix 21056663 bytes sha256 a78f6c61d987a9835c279d3af4c334b17edfdf3606fb03be8bf49bb777a91194
```

The payload keeps the vendor kernel and replaces the initramfs with a copy that appends a second cpio archive containing `/backdoor_marker.txt`, `/bin/backdoor.sh` and an `/etc/rc` that prints `[B12-27-PoC] ATTACKER FIRMWARE BOOTED` to the console — arbitrary code as root on the next boot. Nothing else is changed: same magic, vendor string, version and module name; `make_forged_image.py` recomputes only the inner `series_vmlinux.bix` length/payload CRC-32/header CRC-32 and the outer `.imag` `filesize`, `Data crc` and `header crc`.

As an administrator on the web GUI:

```
POST /cgi-bin/data.cgi?image_upload HTTP/1.1
Host: <switch>:8000
Authorization: Bearer <admin JWT>
Content-Type: multipart/form-data; boundary=----X

------X
Content-Disposition: form-data; name="file"; filename="forged.imag"
Content-Type: application/octet-stream

<forged.imag>
------X--

POST /cgi-bin/data.cgi?image_check HTTP/1.1
Host: <switch>:8000
Authorization: Bearer <admin JWT>
Content-Length: 0

-> {"cgi_res":{"errCode": 0,"message":"1.00.02"}}
```

The switch then flashes `/tmp/upgrade/image/series_vmlinux.bix` to `/dev/mtd5` (or `mtd6`) and reboots into the attacker's firmware. Flipping a single payload byte without fixing the CRC-32 makes the same request return `{"cgi_res":{"errCode": 4,"message":""}}`.

## Emulation Verification

**Level 1 — full-system QEMU (`mipseb`).** The rootfs extracted from the shipped image (initramfs, 80,290,304 bytes) was booted with the IotAgentQemu live harness (`experiments.mvp_guardrailed_harness.FamilyLiveRuntime`), which packs the vendor root read-only into an initramfs and starts `ubusd` and `uhttpd` with the vendor's own command lines:

```
qemu-system-mips -M malta -cpu 24Kf -m 512 -nographic \
  -kernel ~/datasets/kernels/mipseb/vmlinux-4.19.0-21-4kc-malta -initrd <vendor rootfs + harness init> \
  -append "console=ttyS0 rdinit=/init rootfstype=ramfs" \
  -nic user,model=pcnet,net=192.168.0.0/24,host=192.168.0.2,hostfwd=tcp:127.0.0.1:<port>-192.168.0.1:8000
```

The guest reached `ReachOK` (HTTP 200 on `/`, 4,222-byte React index). Because `uhttpd` rejects unauthenticated CGI requests (`401 Unauthorized` for both `image_upload` and `image_check`), the validation chain was exercised by running the real `/www/cgi-bin/data.cgi` inside the booted guest as a CGI — the same environment `uhttpd` gives it (`QUERY_STRING`, `REQUEST_METHOD`, `CONTENT_TYPE`, `CONTENT_LENGTH`, body on stdin). `/tmp/Env_Info.txt` was written with the three lines `Mercury.snos` writes at boot (`SERIES_MAGIC:09600001`, `SERIES_NAME:TEG-RTL93xx`, `MAGIC_NUMBER:0x60520003`). Three images were fetched into the guest with the vendor's own `/bin/curl` over plaintext HTTP and submitted:

| Case | `image_check` response | `/tmp/upgrade/image/series_vmlinux.bix` (md5) | `iss_imagecheck.sh` | `/etc/sophos` |
|---|---|---|---|---|
| forged (backdoored initramfs, CRCs recomputed) | `{"cgi_res":{"errCode": 0,"message":"1.00.02"}}` | `15a1d3736c010fb2c67f4056cbce2588` = attacker's `.bix` | `0` | absent |
| forged, one payload byte flipped | `{"cgi_res":{"errCode": 4,"message":""}}` | not staged | – | absent |
| genuine vendor image | `{"cgi_res":{"errCode": 0,"message":"1.00.02"}}` | `d54be30305359b806413fc959ea865e8` | `0` | absent |

For the forged image the CGI also started `/bin/cgi_upgrade_handle.sh` (`/tmp/Firmware_holding.txt` created), i.e. the device moved on to the flash phase. The device's answer to the forged image is the same as its answer to the genuine one.

![image](image/4_emulation.png)

**Level 2 — `qemu-user`.** The vendor tool itself, run under `qemu-mips`, accepts the forged image and rejects the CRC-broken one:

```
$ qemu-mips -L rootfs rootfs/bin/CreateImage -g 09600001 -d forged.imag -o out
magic number: 0x9600001 / header crc: 0x4ce6af5b / Data crc: 0x8a9faa0e / version: 1.00.02 / Module: IMG-1.00.02   exit=0
$ qemu-mips -L rootfs rootfs/bin/CreateImage -g 09600001 -d forged_bad.imag -o out
strerror:Invalid argument   exit=1
```

![image](image/5_emulation.png)

**Not verified in emulation:** the final flash write (`Mercury.snos` upgrade task, `nandwrite` to `/dev/mtd5`/`mtd6`) and the boot of the forged image on hardware — the Malta guest has no MTD partitions and `Mercury.snos` was not started; the CLI/TFTP and SNMP upgrade paths were checked statically only. Raw logs: `emulation_evidence/` (`level1_transcript.txt`, `level1_run.jsonl`, `level2_createimage.txt`, `commands.sh`, `notes.md`).

## Verification notes

Re-verified against the shipped firmware (SHA-256 matches the queue entry): unpacking chain, header layout, both CRC-32 algorithms (recomputed), the `SCS` gate and `nsgsig` strings in `data.cgi`, absence of `/etc/sophos`, the hard-coded `TEG-RTL93xx` series name, `CreateImage`'s symbol table, and the `nandwrite` / `fw_setsys` strings in `Mercury.snos`. Differences and additions relative to the earlier analysis report (`analysis_batch_12/runs/B12-27/report.md`):

1. That report states there are "0 hits for sophos/nsgsig in the rootfs". `www/static/css/main.ac63532b.chunk.css` does contain `sophosSans` (a font-family name from the React template); it is unrelated to `nsgsig`, and the verify script/conf are indeed absent.
2. Its open point 5 ("is the `iss_imagecheck.sh` result enforced?") is resolved: the result is parsed with `strtol` and compared with 1 (`0x404a64`–`0x404a70`); a board mismatch does abort the upgrade. The check is a substring `grep` against the attacker-supplied `supportlist.txt`, so it does not constrain the payload.
3. Its open point 2 (meaning of `b130867c`) is resolved: it is the payload CRC-32 at header offset `0x18` (offset `0x14` is the tail of the 8-byte `"senao"` string), and `0x04` is the header CRC-32; both use initial state 0 and no final XOR.
4. Its open point 3 (does `data.cgi` check the session?) is resolved: `data.cgi` contains no authentication; `uhttpd` enforces a Bearer JWT and returns `401` without one.
5. New, minor: `image_check` returns success when `/tmp/Firmware.img` does not exist (`0x404850` → `0x404650`), i.e. a missing upload is not reported as an error.
6. New, separate issue (not part of this CVE, static only): `uhttpd` signs and verifies its HS256 JWTs with the hard-coded key `0123456789012345678901234567890X` (symbol `key256`, vaddr `0x41c1f0`, `.data`; read at `0x403384` and `0x40343c`, never written). Token verification additionally consults an in-memory session table (`jwt_table_check`, `0x40845c`), so the practical impact of the key alone was not determined and should be assessed separately (CWE-321).

## Impact

An attacker with an administrator session (`7.2` `AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`; `6.8` `AV:A` on an isolated LAN) — or, distinctly, an unauthenticated man-in-the-middle modifying an administrator-initiated plaintext TFTP/HTTP download (`7.5` `AV:N/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`) — can pass the switch's entire firmware validation chain with a self-checksummed image. According to the static flash-handler path (`Mercury.snos` / `iss_nand_imageupgrade.sh`, not executed in QEMU due to absent MTD hardware), the staged `.bix` image is written to the selected normal or fallback partition (`/dev/mtd5` or `/dev/mtd6`) and booted as root (`S:U`, switch appliance scope), enabling persistent control of the switch: interception or modification of all traffic, credential theft, lateral movement into the management network, and survival of factory resets that only rewrite the running configuration. A backdoored switch is difficult to detect because the running firmware is the attacker's.

## Suggested Remediation

1. Verify a cryptographic signature (e.g. RSA-3072, ECDSA-P256 or Ed25519) over the entire image inside `data.cgi` and `Mercury.snos` before any parsing, with the public key stored in read-only flash or OTP and a fail-closed result; apply it to every entry point (web, CLI/TFTP, SNMP, cloud) and to the `.bix` that is actually written.
2. Remove the `SERIES_NAME == "SCS"` gate so that verification is unconditional, and ship the verifier (or replace it with a library) instead of an external script that may be missing; reject images when the verifier is unavailable.
3. Serve the web GUI over HTTPS only, authenticate firmware downloads (or pin the vendor's key), enforce anti-rollback with a monotonic version counter in protected storage, and fail the upgrade when version-check helpers are missing.

## References

- Firmware URL: https://downloads.trendnet.com/TEG-7124WS/firmware/TEG-7124WS_FW_1.00.02.zip
- Firmware ID: B12-27
- CWE-494: https://cwe.mitre.org/data/definitions/494.html
- CWE-345: https://cwe.mitre.org/data/definitions/345.html
