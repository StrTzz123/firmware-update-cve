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

## CVE Submission Summary

Magewell Ultra Stream HDMI firmware 1.5.372 performs online firmware updates over unauthenticated plain HTTP and validates downloaded packages only with an MD5 hash supplied in the same network response, with no cryptographic signature verification. An adjacent on-path attacker can therefore substitute a forged firmware package that the device accepts and installs when the user confirms the update in the web UI.

- **Affected Product & Firmware:** Magewell Ultra Stream HDMI firmware 1.5.372 (`ultra_stream_hdmi_1_5_372.zip`, hardware rev C / D / E; SHA-256 `65d0c60f946288371cc0ee5bb628838c77ed90296809c18ea0c3f0d2ff54ac93`).
- **Vulnerability Type & CWE:** CWE-494 (Download of Code Without Integrity Check); secondary CWE-347 (Improper Verification of Cryptographic Signature) and CWE-319 (Cleartext Transmission of Sensitive Information).
- **Vulnerable Component / Function:** `/usr/bin/sbox` (`us_upgrade_module::on_http_req_completed` at 0x12bc84 and `c_curl_global_impl::download_internal` at 0x11d31c), plus `libmw_firmware.so` (`c_upgrade_impl::check_firmware_file` at 0x12a58c, CRC32/ProductID checks only).
- **Attack Vector & Preconditions:** Adjacent-network on-path or DNS/DHCP spoofing (CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H); the attacker intercepts the automatic or UI-triggered HTTP manifest request and the user clicks "Update".
- **Confirmed Impact:** Installation of attacker-controlled firmware running as root with persistence across reboots (CVSS 3.1: 7.1 High). Emulation confirmed the automatic plain-HTTP manifest fetch and acceptance of a forged package by the vendor parser.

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
installs when the user clicks "Update" in the web UI. Dynamic verification reproduced the automatic plain-HTTP manifest fetch, trust in the server reply, and acceptance of a forged package by the vendor parser (see Emulation Verification).

## Vulnerability Details

All addresses are virtual addresses in `usr/bin/sbox` (ELF32 ARM EABI5, file offset = VA − 0x10000).
The binary is byte-identical in the rev C, D and E images (sha256 `a69df2c2aaf6f75f…`).

**1. Update servers are hard-coded `http://` URLs.** `us_upgrade_module::create` (0x12ae14) passes
the string at 0x3635e4 to `c_curl_global_impl::set_server_url`; `start_check` (0x12af98) appends
the manifest path (strings at 0x3648b0 and 0x3648cc). No TLS, no pinning, no authentication of
the server.

![image](image/2.png)

**2. The only check of a downloaded package is `md5sum` against a value from the same reply.**
`us_upgrade_module::on_http_req_completed` (0x12bc84) parses the manifest with json11 and copies
`Package` (URL path), `MD5` (key string at VA 0x364d20), `FirmwareVersion`, `SizeByte`,
`BuildDate`, `ChangeLog` of every `Res` entry. `start_online_upgrade` (0x12b1d4) hands the package
URL and that `MD5` string to `c_curl_global_impl::download_internal` (0x11d31c), which after
`curl_easy_perform()` succeeds runs `popen("md5sum <file>", "r")` (format string at 0x363164;
`snprintf`/`popen`/`mw_strstr` calls at 0x11d904 / 0x11d924 / 0x11d958) and looks for the expected
MD5 inside the output with `mw_strstr` (retried once after `mw_strupr`). On a mismatch it logs
`download %s error - file md5` (0x363170), sets status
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
is started by `/usapi?method=do-update&mode=online` (which also accepts the `is-factory`
parameter). `_login_check` (0xfd9b8) lets requests from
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

## Emulation Verification

Set-up: the unmodified vendor Rev E ramdisk (`sbox`, nginx, busybox, libs) on an ARM virt
kernel (`qemu-system-arm -M virt,highmem=off -cpu cortex-a15 -m 512`), with the vendor
`libmw_firmware.so.0.4.161` also tested under `qemu-arm` user-mode emulation. The environment adds
only virtio networking, an `/etc/hosts` entry pointing the three update host names to a local fake
HTTP server inside an isolated network namespace (`unshare -Urn`, loopback only), `sbox` stdout on
the serial console, and a small probe client. Scripts and harness sources are in `poc/emu/` and
`poc/qemu_user/`; the full-system lab can be launched with:

```sh
bash poc/emu/lab.sh _work/v _work/x/e _work/out
```

**Full system, run 2 — automatic check over plain HTTP.** 30 s after `sbox` started, without any
user action, the device fetched the manifest from all three hard-coded hosts; the fake server's
request log shows three `GET /upgrade/Class/Firmware/Streamer10.json HTTP/1.1` requests, and `sbox`
logged `curl_multi_perform - eth0 - http://upgrade.magewell.net responsed` and
`on_http_req_completed: i_status - 1, i_index - 2`:

![image](image/3_emulation.png)

**Full system, run 1 — API trigger and forged reply.** `GET /usapi?method=online-update-check`
from the device's loopback returns `{"result": 0}` (no login) and starts the same check; the same
request from the LAN side returns `{"result": -17}` (login required). A forged `UpdatePolicy` entry
that matches the device is trusted and drives the update logic:

![image](image/5_emulation.png)

**User-mode QEMU — forged package accepted by the vendor parser.** A small ARM harness
(`poc/qemu_user/fwcheck.c`, run as `qemu-arm -L <rev_e_rootfs> ./fwcheck <file.mwf>`) calls
`mw_fw_create` / `mw_fw_get_info` from the firmware's own `libmw_firmware.so.0.4.161` exactly as
`check_firmware_file` does. Both the original vendor package and the forged package (vendor Rev E
plus an added `etc/rcS.d/S99zzpoc` startup script in the ramdisk, with only the CRC32 values
recomputed) were accepted with `mw_fw_create=0` and `mw_fw_get_info=0`; control packages with a
single byte flipped inside `itb.normal` or with a corrupted header CRC32 were rejected with status
`21`:

![image](image/4_emulation.png)

| Verified behavior | Observed evidence | Result |
|---|---|---|
| Device fetches the manifest over plain HTTP from hard-coded hosts | Full-system run 2 console and fake-server log (image 3) | Confirmed |
| Check runs automatically about 30 s after boot, with no user action | Full-system run 2 console: `msg_check_upgrade` 30 s after start | Confirmed |
| Loopback API trigger works without authentication while LAN requests require login | `{"result": 0}` from loopback vs. `{"result": -17}` from LAN (run 1) | Confirmed |
| Server reply is trusted and a matching policy drives the update logic | Full-system run 1 (image 5) | Confirmed |
| Forged package passes the vendor parser with only CRC32s recomputed | `mw_fw_create=0`, `mw_fw_get_info=0` (image 4); CRC-corrupted controls return `21` | Confirmed |

## References

- Firmware URL: https://www.magewell.com/files/firmware/ultra_stream_hdmi_1_5_372.zip
- Firmware ID: B04-25
- Vendor product page: https://www.magewell.com/products/ultra-stream
