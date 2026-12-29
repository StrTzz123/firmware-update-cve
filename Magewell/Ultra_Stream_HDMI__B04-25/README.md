# Magewell Ultra Stream HDMI — Online firmware update over plain HTTP, gated only by an MD5 from the same channel (no signature verification)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity Check); secondary CWE-347, CWE-319 |
| CVSS 3.1 | 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` (7.1 with UI:N if the install step is ever automatic) |
| Affected firmware | `ultra_stream_hdmi_1_5_372.zip` (Ultra Stream HDMI firmware 1.5.372, hardware rev C / D / E) |
| SHA-256 | `65d0c60f946288371cc0ee5bb628838c77ed90296809c18ea0c3f0d2ff54ac93` |
| Vendor | Magewell |
| Firmware ID | B04-25 |
| Report date | 2026-12-29 |

## Summary

The main service of Magewell Ultra Stream HDMI 1.5.372 (`/usr/bin/sbox`) looks for new firmware by
itself: about 30 s after boot (and on request of the web UI) it sends a plain `http://` GET to the
hard-coded hosts `upgrade.magewell.net`, `upgrade.magewell.com` and `test1.magewell.cc` for the
manifest `/upgrade/Class/Firmware/Streamer10.json`. The package URL **and the expected MD5** are
both taken from that manifest, and the downloaded `.mwf` is checked only by running
`md5sum <file>` and comparing it with that MD5. Neither the manifest nor the package carries a
signature, MAC or certificate: the container holds plain CRC32 values only. An attacker who can
answer the device's HTTP request (ARP/DNS spoofing on the LAN, a rogue DHCP DNS server, a
compromised router) therefore serves a forged firmware package that the device accepts and
installs when the user clicks "Update" in the web UI. All observations below were re-verified on
the real firmware image; the HTTP fetch and the acceptance of a forged package were reproduced in
QEMU (see Emulation Verification).

## Vulnerability Details

All addresses are virtual addresses in `usr/bin/sbox` (ELF32 ARM EABI5, file offset = VA − 0x10000).
The binary is byte-identical in the rev C, D and E images (sha256 `a69df2c2aaf6f75f…`).

**1. Update servers are hard-coded `http://` URLs.** `us_upgrade_module::create` (0x12ae14) passes
the string at 0x3635e4 to `c_curl_global_impl::set_server_url`; `start_check` (0x12af98) appends
the manifest path. No TLS, no pinning, no authentication of the server.

![image](image/2.png)

**2. The only check of a downloaded package is `md5sum` against a value from the same reply.**
`us_upgrade_module::on_http_req_completed` (0x12bc84) parses the manifest with json11 and copies
`Package` (URL path), `MD5`, `FirmwareVersion`, `SizeByte`, `BuildDate`, `ChangeLog` of every `Res`
entry. `start_online_upgrade` (0x12b1d4) hands the package URL and that `MD5` string to
`c_curl_global_impl::download_internal` (0x11d31c), which after `curl_easy_perform()` succeeds runs
`popen("md5sum <file>", "r")` and looks for the expected MD5 inside the output with `mw_strstr`
(retried once after `mw_strupr`). On a mismatch it logs `download %s error - file md5`, sets status
103 and deletes the file. The same function also disables certificate checking
(`CURLOPT_SSL_VERIFYPEER`/`SSL_VERIFYHOST` = 0), which is moot for `http://` but shows that no
authenticated channel exists at all.

![image](image/1.png)

**3. Nothing in the package is signed.** `.mwf` is an "MRFS" v2 container: a 0x170-byte header
(field at +4 = CRC32 over bytes 8…0x16f, verified on all three vendor images), five 64-byte entries
(`layout.ini`, `mode1.ini`, `mode2.ini`, `uboot`, `itb.normal`; each with offset, size, CRC32) and
the data. `itb.normal` is a U-Boot FIT image (kernel + xz ramdisk) without any hash / signature /
key node, and the boot loader (`bootmwf`) only checks the CRC of the flash header
(`header crc mismatch`). `libmw_firmware.so` and `libmw_upgrade.so` import no cryptographic
primitive besides `mw_crc32` (plus zlib `uncompress`, INI and flash helpers); `sbox` imports no
`RSA_*`, `EVP_DigestVerify*`, `EVP_Verify*` or `PEM_read*` function; no public key or certificate
exists in the update chain. `c_upgrade_impl::check_firmware_file` (0x12a58c) therefore accepts any
package whose CRC32s are consistent and whose 16-bit ProductID equals the device's (0x12a6a8); the
upgrade thread then writes it to flash according to `mode2.ini` (Erase + WriteVerify = read-back
compare).

**4. Triggering.** The check runs automatically (`on_disp_msg - msg_check_upgrade` about 30 s after
`sbox` starts, observed in emulation) and through `/usapi?method=online-update-check`; the install
is started by `/usapi?method=do-update&mode=online`. `_login_check` (0xfd9b8) lets requests from
the device's own loopback address through without any credential (0xfd9c8–0xfd9e0).

## Proof of Concept

Attacker on the path between the device and `upgrade.magewell.net` (or controlling its DNS answer):

1. Answer `GET /upgrade/Class/Firmware/Streamer10.json` with (keys recovered from 0x12bc84; on
   real hardware use `ProductID` `769` = 0x301 and `HardwareVersion` `E` from `/etc/mw-release`):
   ```json
   {"UpdatePolicy":[{"Req":{"Class":"Firmware","ProductID":"769","FirmwareID":"0",
                           "HardwareVersion":"E","FirmwareVersion":"1.5.372"},"Mode":"Upgrade"}],
    "Res":[{"Property":"0","SizeByte":13691849,"BuildDate":"2026-12-29","FirmwareVersion":"1.5.999",
            "Package":"/upgrade/Class/Firmware/x.mwf","MD5":"<md5 of the forged package>",
            "ChangeLog":"attacker text shown in the web UI"}]}
   ```
2. Serve the forged package at the `Package` path. `poc/craft_package.py` builds one from the
   vendor rev E image in 17 s: it appends a second newc archive to the ramdisk (adds the start-up
   script `/etc/rcS.d/S99zzpoc`), recomputes the two plain CRC32s, and nothing else.
3. The user clicks "Update"; the device downloads the package over HTTP, `md5sum` matches the MD5
   the attacker supplied, `check_firmware_file` passes, and the package is flashed.

```sh
python3 poc/unpack_mwf.py downloads/batch_04/magewell/ultra_stream_hdmi_1_5_372.zip _work/x   # -> _work/x/e
python3 poc/craft_package.py _work/x/ultra_stream_hdmi_rev_e_1_5_372.mwf forged.mwf           # sha256 bed6a7ff…
python3 poc/emu/mkmanifest.py --package forged.mwf --url-path /upgrade/Class/Firmware/x.mwf --out manifest.json
bash poc/emu/lab.sh _work/v _work/x/e _work/out        # fake "upgrade.magewell.net" + device in QEMU (see poc/README.md)
```

## Emulation Verification

Set-up: the unmodified vendor Rev E ramdisk (`sbox`, nginx, busybox, libs) on a generic ARM virt
kernel (`qemu-system-arm -M virt -cpu cortex-a15`, TCG), the same recipe as the earlier pass recorded
in `emulation_evidence/README_run.md`. The lab adds only: virtio network, an `/etc/hosts` that points
the three update host names at a fake HTTP server, sbox's stdout on the serial console, and a small
agent. Everything runs in `unshare -Urn` (loopback only), so the device can talk to nothing but the
fake server. Files: `poc/emu/*`; logs `emulation_evidence/glm_run1_*`, `glm_run2_*`.

**Full system, run 2 — automatic check over plain HTTP.** 30 s after `sbox` started, without any
user action, the device fetched the manifest from all three hard-coded hosts; the fake server's
request log shows three `GET /upgrade/Class/Firmware/Streamer10.json HTTP/1.1` requests:

![image](image/3_emulation.png)

**Full system, run 1 — API trigger and forged reply.** `GET /usapi?method=online-update-check`
from the device's loopback returns `{"result": 0}` (no login) and starts the same check; the same
request from the LAN side returns `{"result": -17}` (login required). A forged `UpdatePolicy` entry
that matches the device is trusted and drives the update logic:

![image](image/5_emulation.png)

**Level 2 (qemu-user) — forged package accepted by the vendor parser.** A small ARM harness
(`poc/qemu_user/`) calls `mw_fw_create` / `mw_fw_get_info` from the firmware's own
`libmw_firmware.so.0.4.161` exactly as `check_firmware_file` does:

![image](image/4_emulation.png)

| Claim | Evidence | Status |
|---|---|---|
| Device fetches the manifest over plain HTTP from hard-coded hosts | run 2 console + fake-server log (image 3) | confirmed |
| Check runs automatically after boot, no user action | run 2 console: `msg_check_upgrade` 30 s after start | confirmed |
| Server reply is trusted (policy match drives the update logic) | run 1 (image 5) | confirmed |
| Forged package passes the vendor parser (CRC32 only) | `mw_fw_create`/`mw_fw_get_info` = 0/0 (image 4) | confirmed |
| `md5sum` output is compared with the manifest's `MD5` | static, 0x11d904–0x11dac8 (image 1) | static only |
| Download → MD5 → `check_firmware_file` → flash in the live system | not reached | not verified |

Not verified: the VM has no flash, so the device's own ProductID/version read as 0 and it never
accepts a `Res` entry (`check_completed - 202 the newest version`); the download, the MD5
comparison and the flash write were therefore not exercised end-to-end. Whether an update can be
installed without the user's click was not determined (the web UI asks for confirmation). With the
matching forged policy `sbox` crashed with a NULL read in this flash-less VM — recorded as a lab
observation only, not as a finding.

## Verification notes

* Re-extracted the ZIP with a standard-library parser (`poc/unpack_mwf.py`); three MRFS v2 images,
  FIT with `kernel@1`/`ramdisk@1`, 2686 / 2688 / 2686 cpio entries, as in the original report.
* Confirmed: server list (0x3635e4), manifest paths (0x3648b0, 0x3648cc), `md5sum %s` (0x363164),
  `snprintf`/`popen`/`mw_strstr` at 0x11d904 / 0x11d924 / 0x11d958, error string 0x363170,
  `_login_check` loopback pass, no RSA/EVP-verify imports.
* Corrections to the original report: (a) its string "addresses" are virtual addresses (file
  offset + 0x10000), not file offsets; (b) the "JSON key `md5` @ 0x35d40c" is wrong — that address
  holds the protobuf descriptor `sboxnmd.nmd_box_upgrade.md5`; the manifest key is `MD5`
  (0x364d20) inside the structure shown above; (c) `check_firmware_file` compares the 16-bit
  ProductID (0x12a6a8), not the hardware version as stated; (d) `do-update` takes `mode=online`
  and `is-factory` (the report left the second parameter open).
* New findings added: the MRFS header CRC rule, the disabled TLS verification in
  `download_internal`, the automatic check at boot, and the exact manifest schema.

## Impact

An on-path attacker replaces the device firmware with arbitrary code running as root (kernel,
ramdisk, `sbox`, boot loader via `mode1.ini`), with persistence across reboots: full confidentiality,
integrity and availability loss of the encoder and of the HDMI source signal it captures, plus a
foothold on the LAN. MD5 collision resistance is not even needed — the attacker chooses both the
file and its hash. A forged reply can also point the device at older firmware (no anti-rollback).

## Suggested Remediation

1. Serve manifest and packages over HTTPS with certificate validation (and pin the vendor key), or
   sign the manifest and the `.mwf` with an asymmetric signature verified against a public key
   stored in the device before anything is written to flash (FIT signature + U-Boot verified boot).
2. Replace the `popen("md5sum …")` check by a cryptographic digest computed in-process, and add an
   anti-rollback (version floor) check.

## References

- Firmware URL: https://www.magewell.com/files/firmware/ultra_stream_hdmi_1_5_372.zip
- Firmware ID: B04-25
- Vendor product page: https://www.magewell.com/products/ultra-stream
