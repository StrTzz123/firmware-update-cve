# B-Optix BO-RT622-G31 — Firmware update chain has no signature verification: an attacker-forged image passes the vendor checks and is flashed by the default plain-HTTP OTA path

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-494, CWE-319 |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` (on-path attacker; read as remote `AV:N/AC:H` the vector scores 8.1) |
| Affected firmware | `BO-RT622-G31-WRT-3.3.3-2512081045-1dcd4b66d5.bin` (NAGTECH EasyWRT 3.3.3, revision `3.3.3-2512081045-1dcd4b66d5`, mediatek/mt7981, aarch64) |
| SHA-256 | `eb4be7a84185c79fc0d4c8cb22a6b6aa3c6a05c57e14cdf8a32f0d4af0feacb9` |
| Vendor | B-Optix (EasyWRT platform also shipped under the SNR/NAG brand) |
| Firmware ID | B03-16 |
| Report date | 2026-12-29 |

## CVE Submission Summary
The BO-RT622-G31 firmware update chain performs no cryptographic signature verification, relying only on an unkeyed CRC32, an unsigned metadata JSON, a size limit, and a model-name check. Because the default-enabled OTA client fetches update metadata and images over plain HTTP and passes accepted images to `sysupgrade -F`, an on-path attacker can install a forged firmware image without credentials. Full-system emulation confirmed that a forged image with a modified rootfs passes every vendor check and is handed to the flash stage.

- **Affected Product & Firmware**: B-Optix BO-RT622-G31 (NAGTECH EasyWRT 3.3.3, `BO-RT622-G31-WRT-3.3.3-2512081045-1dcd4b66d5.bin`, mediatek/mt7981, aarch64)
- **Vulnerability Type & CWE**: Missing firmware signature verification (CWE-347; secondary CWE-494, CWE-319); CVSS 3.1: 8.8 (`CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`)
- **Vulnerable Component / Function**: `/sbin/fwupdated` check function (va `0x404304`), vendor `/usr/bin/fwtool` CRC32 check, and `/sbin/sysupgrade` (`platform_check_image` / `fwtool_check_image`)
- **Attack Vector & Preconditions**: On-path network position (rogue gateway/DNS or WAN MITM) answering plain-HTTP requests to `http://update.snr.systems/update.xml` (auto-update enabled by default, no user interaction), or a malicious/compromised TR-069 ACS
- **Confirmed Impact**: Unauthenticated installation of attacker-controlled firmware yielding persistent root code execution, traffic interception/manipulation, device bricking, and unrestricted downgrade

## Summary
The BO-RT622-G31 router runs an OpenWrt-derived system whose firmware update chain never verifies a cryptographic signature. Every entry point (the default-enabled auto-update over plain HTTP, TR-069, the web upload, the CLI) ends in `/sbin/sysupgrade`, and the only gates are an **unkeyed CRC32** plus the parsing of an **unsigned fwtool metadata JSON** in `/sbin/fwupdated`, a partition-size limit and a model-name string compare. The OTA path additionally calls `sysupgrade -F`. An attacker who can answer the device's request to `http://update.snr.systems/update.xml` (on-path position on the WAN side, rogue gateway/DNS) or who controls the ACS can therefore deliver a firmware image with an arbitrarily modified root filesystem; the device accepts it and runs the NAND flash stage on it. This was reproduced in QEMU: a forged image with an added boot script was accepted by the vendor `fwupdate test` (`check_code 0`), by `sysupgrade -T`, and by the full OTA flow, which launched `sysupgrade -F /tmp/fwupdate.bin` on it.

## Vulnerability Details
**Image format.** The release file is a GNU tar (`sysupgrade-bo-rt622-g31/{CONTROL,kernel,root}`, `root` = SquashFS 4.0/xz) followed by a 200-byte fwtool metadata block at `0xd777f0` (24 zero bytes + 176-byte JSON at `0xd77808`: `{"supported_devices":["bo-rt622-g31"],"version":{...,"customid":""}}`) and a 16-byte trailer at `0xd778b8`: `"FWx0"` | CRC32 (BE) | version `1` | metadata length `200`. Nothing in the file is keyed or signed: the FIT kernel DTB has no `signature*`/`hashed-nodes`/`key-name-hint` nodes, and the rootfs holds no verification key or tool for firmware (the `usign` binary and `etc/opkg/keys/*` serve opkg only and are not referenced by `sbin/sysupgrade` or `lib/upgrade/*`).

**Check chain.** `/sbin/sysupgrade:138` defines `sysupgrade_image_check="platform_check_image fwtool_check_image"`; there is no `fwtool_check_signature`. For this board `platform_check_image` is only a ubus call into the daemon (`lib/upgrade/platform.sh:28-54`):

![image](image/1.png)

`/sbin/fwupdated` (aarch64, stripped, sha256 `8b6031f7…55092`) links `libmxml, libcurl, libubus, libubox, libblobmsg_json, libjson-c, libpthread, libgcc_s, libc` and contains no crypto code or symbol. Its check function (va `0x404304`, reachable through `ubus call fwupdate test {"file":…}`) does the following: compare the first word with a vendor-header magic `0x56190527` (`0x4043ec-0x4043fc`); if it matches, verify a plain CRC32 of the 64-byte header (`0x404454-0x404498`) and of the payload (`0x40449c-0x4044d8`); otherwise (`0x404428-0x404434`) call `0x404124`, which only runs `system("/usr/bin/fwtool -i %s.signature %s")` (string `0x40f5fd`) and parses the result with `jsonfilter … '@.version.customid'` / `'@["supported_devices"]'` (`0x40f620`, `0x40f67d`). The file the vendor code calls the *signature* is just this metadata JSON. Afterwards: partition lookup (`-10`), image size ≤ partition limit (`-8`, fixed 24 MiB for `ubi`), model string compare (`-9`), return `0` (`0x404608`). `fwtool_check_image` (`lib/upgrade/fwtool.sh:5-61`) re-reads the same JSON; the customid mismatch is only fatal when `CONFIG_CUSTOM_ID_LOCK=y`, which `/etc/openwrt.config` does not define.

**The vendor `fwtool` is a modified OpenWrt fwtool with an unkeyed whole-image CRC32.** Its extraction path (`0x400c9c-0x400d3c`) checks the `"FWx0"` magic and requires trailer word 1 (bytes `1a 89 21 bf` in the vendor image, i.e. `0x1a8921bf`) to equal the raw CRC32 register value of `file[0 : len-16]` (`zlib.crc32(body) ^ 0xffffffff`), otherwise it prints `CRC error` and exits 1. This is an integrity check against corruption, not against an attacker: the value is recomputed in a few milliseconds (`poc/forge_image.py`). A forged image that simply reused the vendor trailer was rejected (`CRC error`, `check_code -5`); the same image with the recomputed CRC was accepted.

**`--force`.** The OTA path always passes `-F` (`sbin/sysupgrade:38` sets `FORCE=1`), which turns any failed check into a message (`sbin/sysupgrade:202-214`):

![image](image/2.png)

**OTA path (default on).** `etc/config/autoupdate` has `enable '1'`, `mode 'forced'`, `period '12'` hours; `/usr/sbin/cpe-tools` drives `fwupdate.check` / `fwupdate.update`. `fwupdated` reads `uci system.@system[0].fwupdate_xml_url` and falls back to its built-in default `http://update.snr.systems/update.xml` (string `0x40f56e`), fetches it with libcurl (query string carries build date, firmware revision, WAN MAC and model), parses the elements `url` (the download link), `archive` (a `0/1` flag, where `1` selects a zip archive whose entry is named by `file_name`), `file_name`, `version`, `buildtime`, `release_notes`, `force_update`, downloads the payload to `/tmp/fwupdate.bin`, runs the check function on it and, only when its error code is 0 (`0x4032a4-0x4032a8`, so `-F` never bypasses the daemon's own check), executes (va `0x4032ac-0x4032b4`):

![image](image/3.png)

**Other entry points, same absence of verification.** TR-069: `usr/share/easycwmp/functions/download:57,60` fetches the ACS-supplied URL with curl and `:104` runs `/sbin/sysupgrade $dwfile` (default ACS URL `http://acs.local:7547`, `etc/config/easycwmp:24`). Web UI: `usr/lib/lua/luci/controller/web/system_firmware.lua:30` runs `sysupgrade -T` on the upload and `:118` flashes it (served under the `admin` web tree, which returns the login page with HTTP 403 to unauthenticated requests, so it requires admin authentication). The MQTT communicator can trigger `fwupdate update` but is disabled by default (`etc/config/cpe-tools:12`). No path compares version numbers, so downgrades are unrestricted. The accepted tar is finally written by `nand_upgrade_tar` (`lib/upgrade/nand.sh:287`, `:317` `tar … | mtd write`, `:327`/`:332` `ubiupdatevol`).

## Proof of Concept
Attacker model: a host that can answer the device's plain-HTTP request for `update.xml` and the payload (MITM on the WAN path, rogue DHCP/DNS gateway, or a malicious ACS for the TR-069 path). No credential, key or device access is needed. Scripts are in `poc/` (see `poc/README.md`).

1. Forge the image — replace the squashfs by one that contains an extra boot script `/etc/init.d/b0316poc` (+ `rc.d/S99b0316poc`, a line in `/etc/banner`), rebuild the tar, keep the vendor metadata block verbatim and recompute the CRC32:
   `python3 -I poc/forge_image.py <vendor.bin> <workdir> tampered.bin` → 14,203,096 bytes, sha256 `ab418affd37582d2e9d634a485e5f3bc94480795e8d5e1e08202b59f5a504421`, trailer CRC `0x1a8921bf` → `0x3d3066d3`.
2. (Optional, Level 2) Let the vendor tool judge both images on the host with `qemu-aarch64 -L <rootfs> <rootfs>/usr/bin/fwtool -i /tmp/x.signature <image>`: vendor image → exit 0; forged image with the vendor trailer → `CRC error`, exit 1; forged image with recomputed CRC → exit 0 (`poc/logs/fwtool_qemu_*.txt`).
3. Serve `poc/update.xml` (higher `buildtime`, `force_update=1`, `url` pointing at the forged image) and the forged image on port 80 for the name `update.snr.systems`, then trigger the device's own update: `ubus call fwupdate update '{}'` (or wait for the 12-hour auto-update). The device fetches everything over HTTP, reports `error_code 0` and runs `sysupgrade -F /tmp/fwupdate.bin`.
4. Local variant of the same check chain: `ubus call fwupdate test '{"file":"/tmp/tampered.bin"}'` → `check_code 0`; `sysupgrade -T /tmp/tampered.bin` → exit 0.

## Impact
An on-path attacker or a malicious/compromised ACS gains full, persistent control of the router: the forged squashfs runs arbitrary code as root at boot (the PoC adds an init script), survives reboots and re-flashing of the original firmware is not forced (no anti-rollback). All traffic through the device (credentials, DNS, HTTPS via a rogue CA installed by the firmware) can be observed or manipulated, and the device can be enrolled in botnets or bricked on purpose. Because auto-update is enabled in `forced` mode by default and needs no user interaction, the attack surface is every device that can reach the Internet.

## Suggested Remediation
1. Sign firmware images (e.g. OpenWrt `ucert`/`usign` or an Ed25519/RSA-PSS signature over the tar + metadata) and verify the signature against a public key stored in the device before `fwupdate test` returns success and inside `sysupgrade`; remove the `sysupgrade -F` call from the OTA path.
2. Fetch `update.xml` and the payload over HTTPS with certificate validation and pinning, and make `fwupdate_xml_url` accept only `https://` URLs; the same for TR-069 downloads.
3. Add an anti-rollback counter / minimum version check and enable bootloader (U-Boot FIT) verification of the kernel.

## Emulation Verification
Level: **full-system QEMU**, arch aarch64 (`qemu-system-aarch64 -M virt -cpu cortex-a53 -smp 2 -m 1024 -accel tcg`, QEMU 10.2.1). The environment boots Debian bookworm `linux` 6.1.0-50-arm64 with the unmodified vendor rootfs as initramfs (`poc/emu/emu_build.py`, 2747 vendor nodes); the init script loads 9 virtio/net modules and then runs `exec /sbin/init`, starting vendor procd, netifd, uhttpd, rpcd, ubusd and `/sbin/fwupdated` (board name `bo-rt622-g31`). A baseline check of `emulation_evidence/` confirmed that all 6/6 `inputs.sha256` values match the files re-extracted from the firmware and that the stock userland boots and serves uhttpd.

Command (one VM, inside a private `unshare -Urn` netns; full argv in `poc/emu/logs/run3/qemu.cmd`, raw logs in the same directory): `bash poc/emu/run_vm.sh <emu_dir> <out_dir> 600`, running the guest scripts `poc/emu/guest/cmd-1.sh` and `cmd-2.sh`.

Environment setup outside the unmodified vendor tree: the Debian 6.1 kernel provides PL011/virtio support on `virt`; `insmod mtd.ko` + `mount --bind /tmp/mtd.txt /proc/mtd` supply the MTD partition table read by `fwupdated` (so partition lookup succeeds); `/etc/hosts` pins `update.snr.systems` to the test server on 192.168.1.2 acting as the on-path attacker over plain HTTP. Vendor binaries were unmodified (md5 of `fwupdated ec294f56…`, `sysupgrade 7e4962db…`, `fwtool 61fa894b…` logged).

Observed in the guest:

| Step | Input | Result |
|---|---|---|
| A `ubus call fwupdate test` | original vendor image (md5 `7f259656…`) | `error_code 0`, `check_code 0` |
| B `ubus call fwupdate test` | forged image (md5 `d4c8d584…`) | `error_code 0`, `check_code 0` — identical to the vendor image |
| B `sysupgrade -T` | forged image | exit 0 |
| C `ubus call fwupdate test` / `sysupgrade -T` | 65536 random bytes | `check_code -5` / exit 5 (`Bad Magic Number`) |
| C `sysupgrade -F -T` | same random bytes | `Image check 'platform_check_image' failed but --force given - will update anyway!`, exit 0 |
| D `sysupgrade -T` | vendor image without metadata block | exit 5 (metadata is required by the `fwupdate test` step) |
| E `ubus call fwupdate check` | — | device sent `GET /update.xml?fw=20251208&version=…&mac=…&model=BO-RT622-G31…` with `Host: update.snr.systems` to port 80; reply `need_update 1`, `force 1` |
| H `ubus call fwupdate update` | — | `GET /B03-16-poc-fwupdate.bin` over HTTP, `/tmp/fwupdate.bin` md5 `d4c8d584…` = forged image, reply `error_code 0`, process `/bin/sh /sbin/sysupgrade -F /tmp/fwupdate.bin`, then `sysupgrade nand /tmp/fwupdate.bin`, flash stage, `reboot: Restarting system` |

![image](image/4_emulation.png)

![image](image/5_emulation.png)

The dynamic results match the static findings: no signature check exists (a rootfs with an added init script is indistinguishable from the vendor image to every check); integrity relies on an unkeyed CRC32 (the forgery reusing the vendor trailer was rejected with `CRC error` / `check_code -5`, and accepted once the CRC32 was recomputed); `-F` downgrades a failed sysupgrade check to a warning; and OTA uses the built-in plain-HTTP URL (`archive=0` plain-image form) and ends in `sysupgrade -F` after `fwupdated` returns `error_code 0`. The update was triggered via `ubus call fwupdate update`, the same ubus method invoked by the periodic `cpe-tools` auto-update timer.

## References
- Firmware URL: https://data.nag.wiki/B-Optix%20WiFi/Firmware/EasyWRT%20Firmware/3.3.x/3.3.3/BO-RT622-G31-WRT-3.3.3-2512081045-1dcd4b66d5.bin
- Firmware ID: B03-16
- Evidence: `poc/` (forge script, guest scripts, raw emulation and static logs), `emulation_evidence/` (baseline boot of the stock userland)
