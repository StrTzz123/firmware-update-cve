# D-Link DIR-1260 — auto-update over plaintext HTTP with TLS verification disabled, "signature" is a public-keyed MD5 (on-path attacker can flash arbitrary firmware)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-295 (Improper Certificate Validation), CWE-494 (Download of Code Without Integrity Check), CWE-798 (Use of Hard-coded Cryptographic Key) |
| CVSS 3.1 | 7.1 `CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H` |
| Affected firmware | `2026.06.19-16.06_DIR_1260_MT7621D_NON4RU_4.5.2_release.bin` (4.5.2, DATAMODEL 2.189.3) |
| SHA-256 | `a7455b914543860feb722b982a7afc510d3857575acace4774b7801cd037e3a3` |
| Vendor | D-Link (build "D-Link Russia", update host `fwupdate.dlink.ru`) |
| Firmware ID | B15-10 |
| Report date | 2026-12-29 |

## CVE Submission Summary

D-Link DIR-1260 firmware 4.5.2 ships a factory-enabled auto-update service that retrieves update metadata and images over plaintext HTTP with TLS verification disabled, and validates firmware authenticity only with `MD5(hardcoded_key || image)` using a key embedded in the firmware. An on-path attacker can therefore supply a forged update descriptor and arbitrary firmware image, which the router downloads and flashes after administrator confirmation in the setup wizard or a TR-069 ACS `Download` command. Full-system emulation confirmed the factory defaults, plaintext HTTP requests, and retrieval of a forged image by the vendor updater.

- **Affected Product & Firmware:** D-Link DIR-1260, firmware 4.5.2 (`2026.06.19-16.06_DIR_1260_MT7621D_NON4RU_4.5.2_release.bin`, DATAMODEL 2.189.3)
- **Vulnerability Type & CWE:** Improper certificate validation and use of a hard-coded cryptographic key for firmware integrity/authenticity (CWE-295 primary, CWE-494, CWE-798); CVSS 3.1: 7.1 (`CVSS:3.1/AV:A/AC:H/PR:N/UI:R/S:U/C:H/I:H/A:H`)
- **Vulnerable Component / Function:** `libglobal.so` `d_firmware_open` (@0x2b058), `d_firmware_autoupdate_check` (@0x2a364), and `d_netutils_download_by_url` (@0x60398); jRPC `Download` handler (`rpc_download.c`)
- **Attack Vector & Preconditions:** Adjacent-network on-path attacker (e.g., ARP/DNS spoofing or rogue gateway, AC:H) intercepting plaintext HTTP update traffic; requires user interaction (UI:R) via the administrator accepting the wizard update prompt or an authorized TR-069 ACS `Download`
- **Confirmed Impact:** Installation of attacker-controlled firmware yielding persistent root-level control of the gateway

## Summary

The DIR-1260 firmware 4.5.2 (MT7621D, "deuteron" software platform) has a factory-enabled auto-update service that
talks to `fwupdate.dlink.ru` over **plain HTTP** (`http://` is prepended when the server has no scheme) through a
shared curl helper that **explicitly disables certificate verification**. The only authenticity check a downloaded
image has to pass is `MD5(hardcoded 16-byte key || image)` compared with a 16-byte trailer plus the magic
`00C0FFEE` (`libglobal.so:d_firmware_open`); the key ships in every firmware image, so it is a checksum, not a
signature. An attacker who is on the network path (ARP/DNS spoofing on the LAN, a rogue gateway) can therefore
answer the router's update requests with a forged descriptor and an arbitrary firmware image; when the
administrator accepts the "new firmware available" prompt of the vendor setup wizard (or a TR-069 ACS issues
`Download`), the router downloads and flashes the attacker's image with full, persistent control of the device.
Full-system emulation confirmed the factory-enabled update configuration, plaintext HTTP communication with
`fwupdate.dlink.ru`, and the download of a forged image by the vendor updater.

## Vulnerability Details

**1. The firmware "signature" is MD5 with a published key** — `usr/lib/libglobal.so` (670,648 B; all `libd_*.so`
are symlinks to it, e.g. `libd_firmware.so`), function `d_firmware_open` @0x2b058, inlined block 0x2b4d0-0x2b65c
(log tag `firmware_check_signature` @0x94c2c):

```c
if (filesize < 0x80)                         -> "Too small fw"        (0x2b4f4, str 0x947b4)
if (be32(image[filesize-4:]) != 0x00C0FFEE)  -> "Wrong magic or version" (0x2b53c-0x2b57c, str 0x947c4)
key = hex2bin("feb007bdabac4b40bff2b216aa23e597");            // rodata 0x947dc, call 0x2b5a8
MD5: init(0x2b5b8), append(key,16)(0x2b5d0), append(image, filesize-0x14)(0x2b5e8), finish(0x2b600)
if (memcmp(image+filesize-0x14, digest, 16)) -> "Wrong signature!" (0x2b618 / 0x2b63c, str 0x94800)
s0 = 2; -> "Signature OK!"                                              (0x2b64c / 0x2b654, str 0x94814)
```

![image](image/1.png)

Re-computed on the shipped image: `MD5(fe b0 07 bd ab ac 4b 40 bf f2 b2 16 aa 23 e5 97 || image[0:15054677])` =
`e05ef0b9c0cb7e96c00352ecacf53fb6` = the stored trailer, so the algorithm is reproduced byte-exactly. In the
15,054,697-byte image, the 20-byte trailer (`len-0x14`) starts at file offset 0xE5B781; the `DTLT` magic is at
0xE5B769 (`len-0x2c`), 0xE5B755 (`len-0x40`) is the end of the SquashFS filesystem (SquashFS 4.0/xz at 0x340000),
and the DTLT/DATAM record from magic to trailer is 24 bytes. No public-key verification exists for images:
`fw_upgrade`, `deuteron` and `anweb` import no crypto primitives, the OpenSSL/TLS imports of `tr069` belong to its
ACS connection, and `d_firmware_open` has exactly one caller (0x44044, the RPC handler tagged
`jrpc_srv/rpc/rpc_download.c`). The check is *enforced* (that handler aborts when `d_firmware_open` fails) but
cannot provide authenticity.

**2. Plaintext auto-update channel with TLS verification switched off.** The service is configured through
`Device.Services.Autoupdate.*` (code in `usr/lib/libdeuteron_modules.so`: scheduler entry `dsched_Autoupdate`
@0x181624 -> worker 0xd6e14, which calls `d_firmware_autoupdate_check(address, "DIR_1260_MT7621D_NON4RU",
"4.5.2")` at 0xd6f84; start/stop helper 0xd6970; parameter-change handler `handler_autoupdate` 0x1284ec).
`d_firmware_autoupdate_check` @0x2a364 in `libglobal.so`:

* 0x2a3c4-0x2a3ec: if the server address contains no `"://"`, `"http://"` (0x942cc) is prepended — the factory
  address is the bare host name `fwupdate.dlink.ru`.
* It fetches `<server>/dislocation`, `<server>/<dir>/exclude`, `<server>/<dir>/latest`, `<server>/<dir>/<name>.des`
  (keys `extension`, `version`, `md5sum`) and stores the result as `FirmwareStatus/FirmwareURL/FirmwareVersion/
  FirmwareMD5`. The expected MD5 comes from the `.des` file downloaded over the same channel.
* All transfers go through `d_netutils_download_by_url` @0x60398: `curl_easy_setopt(curl, CURLOPT_SSL_VERIFYPEER=0x40, 0)`
  at 0x6079c and `curl_easy_setopt(curl, CURLOPT_SSL_VERIFYHOST=0x51, 0)` at 0x607b8. `d_netutils_upload_by_url`
  @0x54a5c contains the identical pair (0x55058 / 0x55070). Even an `https://` address would not be authenticated.

![image](image/2.png)

**3. From "new version available" to flash.** `srv/anweb/apps/wizard/modules/autoupdate-dsysinit.js`:
`check()` sets `Device.Services.Autoupdate.Check. = true` and waits for `FirmwareStatus == "Available"`;
the wizard's `updateAvail` page (`wizard/pages/status/page.tpl.html`) offers Yes/No, and `runUpdate()` calls
`autoupdate.start()` = `cpe.Download("Firmware", FirmwareURL, FirmwareMD5)`. That is the jRPC `Download`
command handled by `rpc_download.c` (`update_firmware`, strings `MD5FromRequest`/`MD5FromFile`), which downloads the
image with the curl helper above and hands it to `d_firmware_open` -> `/usr/bin/fw_upgrade -f <image> -l
/tmp/fw_upgrade_layout`. A TR-069 ACS `Download` reaches the same handler. Although the periodic update check is
autonomous, downloading and flashing a new image is triggered by the administrator clicking **Yes** on the wizard
page or by a TR-069 ACS `Download`, which corresponds to `UI:R` in the CVSS vector.

**Attack:** an on-path attacker answers the four plaintext requests with a forged descriptor (any version string,
any MD5) and serves a modified image whose 20-byte trailer is recomputed with the public key. Both the
request-vs-file MD5 comparison and the device-side keyed-MD5 check are satisfied by construction.

## Proof of Concept

`poc/forge_firmware.py` (pure Python) implements the vendor algorithm:

```sh
python3 poc/forge_firmware.py verify  <original.bin>                       # trailer == MD5(key||image)  -> MATCH
python3 poc/forge_firmware.py forge   <original.bin> evil.bin --name DIR_1260_PWNED_B15-10 [--squashfs new.sqfs]
python3 poc/forge_firmware.py control <original.bin> control.bin --name DIR_1260_PWNED_B15-10   # original trailer kept
```

The forged image differs from the vendor image only in the uImage name field, the recomputed uImage header CRC
and the 20-byte trailer (32 differing bytes, same size 15,054,697); any content can be placed in the image before
`stamp()` — the device check covers nothing but the keyed MD5.

![image](image/3.png)

End-to-end scripts (fake update server + DNS answers, full-system VM driver) are in `poc/emu/`:
`fake_server.py` (imitates `fwupdate.dlink.ru`), `vmd.py` + `run_vm.sh` (boots the router and drives the PoC),
`build_initrd.py`, `lab/` (guest lab shell). Network interception of the router's own requests was emulated by
answering on the address the router resolves `fwupdate.dlink.ru` to (192.0.2.1) after adding a route to it; no
device setting and no vendor file was changed for that step.

## Impact

An adjacent, on-path attacker needs no credentials and no software exploit: during initial setup (or any later
wizard/ACS firmware update) the router can be made to install attacker-controlled firmware, which yields full
root-level and persistent control of the gateway (traffic interception/modification of the whole LAN, botnet
participation, lateral movement).

## Suggested Remediation

1. Serve all update information and images over HTTPS from a fixed host with certificate verification enabled
   (remove the `CURLOPT_SSL_VERIFYPEER/VERIFYHOST = 0` settings and the implicit `http://` prefix).
2. Replace the keyed-MD5 trailer by a real signature (e.g. Ed25519/ECDSA over the image) verified against a
   public key stored in the bootloader/rootfs of the device; never rely on a secret shipped inside the firmware.
3. Fetch the expected digest only from the signed metadata and reject unsigned/unparseable descriptors.

## Emulation Verification

* **Full-system QEMU execution.** `qemu-system-mipsel -M malta -cpu 24Kf -m 320 -accel tcg -kernel
  vmlinux-4.19.0-21-4kc-malta -initrd boot.cpio.gz -append "console=ttyS0 rdinit=/lab/init ..." -nic
  user,model=pcnet,restrict=off,host=192.168.0.2 -no-reboot`, run inside `unshare -Urn` (loopback-only
  namespace; the only reachable "Internet" is the fake server). The vendor SquashFS tree (kernel, 2,747 entries,
  137 device nodes) is repacked as the initramfs and the **unmodified vendor `/sbin/init` runs as PID 1**.
  Command: `bash poc/emu/run_vm.sh <work> <fw> <forged.bin> <control.bin>`.
* **Observed runtime behavior:** vendor boot reaches `Boot time (phase 2)`;
  `anweb` serves the wizard page (HTTP 200 through hostfwd); `dmsc get Device.Services.Autoupdate.` on the
  untouched factory state shows `Enable = true`, `Period = 43200`, `Server.1.Address = 'fwupdate.dlink.ru'`.
  After `set Device.Services.Autoupdate.Check.=true` the router itself connects to **port 80** of
  `fwupdate.dlink.ru` (vendor log: `file_download: curl_easy_perform() failed 7 ... Failed to connect to
  fwupdate.dlink.ru port 80`), and once the attacker server is reachable it fetches `GET /dislocation` with
  `Host: fwupdate.dlink.ru` from the fake server.

![image](image/4_emulation.png)

Issuing the wizard's download request (`dmsc -s <<< "download firmware <URL>"` = jRPC `Download`,
`FileType=Firmware`) makes the vendor updater fetch the **forged image (15,054,697 bytes) over plain HTTP from the
attacker**, after which `d_firmware_open` is invoked on the downloaded image (`firmware_check_size`):

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| Auto-update enabled by default, server `fwupdate.dlink.ru` (no scheme) | Confirmed (`dmsc get` on factory state) |
| Device uses plaintext HTTP, port 80 | Confirmed (vendor curl log, attacker access log with `Host: fwupdate.dlink.ru`) |
| `http://` is prepended to the bare server address | Confirmed (log string `server 'http://fwupdate.dlink.ru'`) |
| Download RPC fetches the URL supplied for the firmware image | Confirmed (forged 15,054,697-byte image served to and downloaded by the device over HTTP) |

## References

- Firmware URL: https://ftp.dlink.ru/pub/Router/DIR-1260/Firmware/2026.06.19-16.06_DIR_1260_MT7621D_NON4RU_4.5.2_release.bin
- Firmware ID: B15-10
- Evidence: `emulation_evidence/` (boot and PoC run logs), `poc/` (`forge_firmware.py` and `poc/emu/` scripts)
