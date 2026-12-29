# Dinstar C60U series — firmware update packages are protected only by keyless XOR-32 checksums (no signature verification)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 Improper Verification of Cryptographic Signature (secondary CWE-345 Insufficient Verification of Data Authenticity) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `2.60.11.13.4_1797915206.rom` (Dinstar C60U series, RomVersion 2.60.11.13.4, upgrader 1.0.0.62) |
| SHA-256 | `f1b10f8f61180875b02ebb3d6b660225987d51cfe2f3292d9565beca9591fa6e` |
| Vendor | Dinstar |
| Product | C60U / C60UP / C60U-W / C60UP-W / C60U-T / C60UP-T |
| Firmware ID | B08-19 |
| Report date | 2026-12-29 |

## CVE Submission Summary

Dinstar C60U series IP phones validate firmware update packages only with unkeyed XOR-32 checksums and perform no cryptographic signature verification. An attacker with an administrator Web UI session (or on-path interception of cleartext auto-provisioning) can submit a modified `.rom` package that passes `/basic/bin/upgrader` validation. Full-system QEMU emulation confirmed that the unmodified vendor upgrader accepts forged packages and enters `upgrader_burn_flash`, while rejecting stale-checksum controls.

- **Affected Product & Firmware:** Dinstar C60U / C60UP / C60U-W / C60UP-W / C60U-T / C60UP-T; firmware `2.60.11.13.4_1797915206.rom` (RomVersion 2.60.11.13.4, upgrader 1.0.0.62)
- **Vulnerability Type & CWE:** CWE-347 Improper Verification of Cryptographic Signature (secondary CWE-345 Insufficient Verification of Data Authenticity)
- **Vulnerable Component / Function:** `/basic/bin/upgrader` — `upgrader_rompack_check` at VA 0x152D8
- **Attack Vector & Preconditions:** Remote crafted `.rom` delivery via administrator Web UI upload (CVSS 3.1: 7.2, `PR:H`), or interception of unencrypted auto-provisioning downloads
- **Confirmed Impact:** Unauthorized kernel/rootfs modification enabling persistent code execution on the IP phone (`C:H/I:H/A:H`); forged packages confirmed to pass validation into the flash routine

## Summary

Every firmware update channel of the Dinstar C60U series ends in the same program, `/basic/bin/upgrader`,
which validates the `.rom` package and writes it to the NAND partitions. That program never verifies a
signature: the only integrity values in the `MORR`/`TAPR` container are XOR-32 sums that anybody can
recompute, and the single cryptographic digest in the code (SHA-256) is taken only for one OEM id and is
unkeyed as well. An attacker who supplies a crafted `.rom` through an administrator web upload session — or who intercepts an
unencrypted auto-provisioning download — faces no cryptographic signature gate in `/basic/bin/upgrader`. In
full-system QEMU emulation, the unmodified vendor `upgrader` accepted kernel-partition-modified `.rom` images
(both via XOR-32 collision and via recomputed XOR-32 fields) and proceeded into `upgrader_burn_flash`, while
rejecting stale XOR-32 controls.

## Vulnerability Details

**Container.** The `.rom` file is a `MORR` header (0x80 bytes) followed by a `TAPR` table at 0x8C
(0x2C bytes per partition) and the partition payloads. Shipped image: 6 partitions
(id 0 IPL/bootloader, 2 kernel uImage, 3 SquashFS rootfs, 4 JFFS2 config, 6 boot resources, 255 upgrader).

**Verifier.** `/basic/bin/upgrader` (72,388 B, ARM EABI5 hard-float, stripped, sha256
`30d0b73d865458a5f4e27881a3e8b9cb63454c48a4238abbcd573b5b2f5e67a6`), function `upgrader_rompack_check` at
VA 0x152D8 (called from `main` at 0x13952; a negative return aborts before flashing at 0x13962/0x13BC2).
Its dynamic import table contains no signature primitive at all — only `SHA256_Init/Update/Final` and the
built-in TEA/MD5 licence code (`poc/static_evidence.txt`).

Checks performed, in the order the vendor binary logs them:

1. `MORR` magic (0x15302–0x1530C), header size, fixed S-box de-obfuscation of the header fields, header checksum.
2. Hardware-version / device-id compatibility (`Cross-compatible upgrade: hardware_version=60, rom_device_id=60`).
3. **Per-partition header XOR-32** (0x15856–0x15876): the 11 words of a `TAPR` entry must XOR to `"TAPR"^0x20`
   (`partition_header_checksum`, field +0x08) → `UPD_MSG_PART_HEADER_CHECKSUM_ERR` (ID -92).
4. **Per-partition payload XOR-32** (0x15896–0x158AE): XOR of the payload words must equal `TAPR+0x24`
   (`partition_checksum`) → `UPD_MSG_PART_CHECKSUM_ERR` (ID -91).
5. Per-partition version compare; `process_type == 1` in the ROM header logs `"rom force upgrader!"`
   (0x15A38–0x15A3C → 0x16330) and skips it — the anti-rollback switch is an unauthenticated header field.

![image](image/1.png)

No key, nonce or secret enters any of these values. On the shipped file, `XOR32(payload) == TAPR+0x24` for all six
partitions and header+0x28 (`rom_checksum`) equals the XOR of the six stored partition checksums
(`python3 poc/morr_forge.py info`, image 3). A 4-byte-aligned change plus a compensating change anywhere else
in the same partition leaves both sums untouched.

**The only hash — and its gaps.** `SHA256_Update/Final` plus `memcmp` at 0x15DC2–0x15E06 is reached only when
the de-obfuscated header field `oem_id == 8` (0x1550A–0x15512); this image carries `oem_id: 2`, and even for
OEM 8 the branch is fail-open: `header_size <= 0x7F` logs `"ignore aes decrypt, invalid rom header size"`
and continues (0x15330–0x15334 → 0x15DB4). The digest itself is stored in the header, so it authenticates nothing.

![image](image/2.png)

![image](image/3.png)

**Entry points** (inventory from the original analysis, strings-level): Web UI upload over HTTPS
(`lighttpd` + `fcgiserver.fcgi`, admin session), auto-provisioning (`autop`, `Config.Firmware.Url`, DHCP option 66,
MD5 taken from the same server), TR-069 `cwmp:Download` (`rcpe`), SD card/USB, and the CLI
`/basic/bin/upgrader <rom>`. None of them adds a verification step; all converge on the function above.

## Proof of Concept

Tools are in `poc/` (`morr_forge.py`, `forge_all.py`, `emu/`). Only the kernel partition (id 2, uImage at
0x4F194) is touched: its 32-byte image-name field is replaced by `FORGED-B08-19-PoC`.

```sh
unsquashfs -o 2643400 -d rootfs 2.60.11.13.4_1797915206.rom      # squashfs starts at 0x2855C8
python3 poc/morr_forge.py info 2.60.11.13.4_1797915206.rom        # XOR-32 values stored in the container
python3 poc/forge_all.py 2.60.11.13.4_1797915206.rom out/         # builds the images below
# full-system run: see poc/README.md (bash poc/emu/run.sh <name> <images...>)
```

| Image | Modification | Stored XOR-32 values | Vendor upgrader result |
|---|---|---|---|
| `1_pristine.rom` | none | original | accepted → `need upgrade … partition` → `upgrader_burn_flash` |
| `2_name_only_nofix.rom` | name changed | untouched, now stale | **rejected**: `partition_checksum_cal:9a07b4b0 checksum:f66ac884`, `UPD_MSG_PART_CHECKSUM_ERR`, ID -91 |
| `3_name_fix_tapr.rom` | name changed, `TAPR+0x24` recomputed | partition-header XOR stale | **rejected**: `UPD_MSG_PART_HEADER_CHECKSUM_ERR`, ID -92 |
| `4_name_xor_collision.rom` | name changed, uImage header CRC recomputed (still a valid uImage), 8 bytes behind the NUL solved so the XOR of all changed words is 0 | **identical to the vendor image** | **accepted** → `need upgrade kernel partition` → `upgrader_burn_flash` |
| `5_name_restamp_xor32.rom` | name changed, `TAPR+0x24`, `TAPR+0x08` and header+0x28 recomputed (three keyless XOR-32) | recomputed | **accepted** → `need upgrade kernel partition` → `upgrader_burn_flash` |

Image 4 needs no checksum edit at all; image 5 demonstrates recomputing the three keyless XOR-32 fields
(`TAPR+0x24`, `TAPR+0x08`, `header+0x28`), which statically suffices for fixed-size partition edits (changing
partition sizes or `MORR` header fields such as `rom_size`/`process_type` would additionally require updating
the `0x15E42` ROM header checksum, which was not re-derived here; XOR-32 compensation within a padded partition
avoids changing `rom_size`).

## Impact

An attacker holding an administrator Web UI session (or intercepting a cleartext auto-provisioning fetch, or
using physical SD/USB media) can pass modified partition payloads past `upgrader_rompack_check` into
`upgrader_burn_flash`: modified kernel or SquashFS rootfs content yields persistent code execution on the IP
phone (`C:H/I:H/A:H`), subject to any separate bootloader signature enforcement. While `process_type == 1`
skips per-partition version checks (`0x15A38`), flipping `MORR` header fields also requires updating the
`0x15E42` header checksum (whereas keeping the current or newer version string in a modified partition payload
requires no `MORR` header change).

CVSS: Primary score `7.2` (`CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H`) models administrator Web UI upload
(`PR:H`). Conditional unauthenticated provisioning vectors score `7.5`
(`CVSS:3.1/AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`) for adjacent-LAN DHCP option 66 provisioning interception and
`8.1` (`CVSS:3.1/AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H`) for routed on-path MITM against a cleartext HTTP
`Config.Firmware.Url` fetch.

## Suggested Remediation

1. Sign every `.rom` (e.g. Ed25519 or ECDSA P-256 over header + `TAPR` table + all payloads) and verify the
   signature with a vendor public key stored in the device before any partition check or flash write; remove the
   `oem_id` condition and the fail-open path.
2. Enforce the same signature check in the bootloader before booting a newly written kernel/rootfs, and replace
   XOR-32 by a cryptographic digest (SHA-256/256+) for corruption detection.
3. Derive rollback/force policy (`process_type`, `sw_protect`, version floor) from device-held state, not from
   package header fields.

## Emulation Verification

- **Environment: full-system QEMU** (`qemu-system-arm` 10.2.1, `-M virt -cpu cortex-a15`, 2 vCPU, 512 MB, TCG),
  Debian kernel `vmlinuz-6.1.0-50-armmp` + virtio modules; initramfs = the extracted firmware rootfs plus test
  files. The firmware's own BusyBox init/rcS runs and brings up `lighttpd`/`fcgiserver.fcgi`/`pmonitor`
  (HTTPS `GET /` returned 200 with a body byte-identical to the firmware `index.html`; logged in `emulation_evidence/`).
- **Command under test (inside the guest):** `/basic/bin/upgrader /lab/roms/<image>` — vendor binary unmodified
  (sha256 `30d0b73d…` printed on the console), started the way the phone starts it.
- **Environment stand-ins** (no vendor file changed): `/config` = tmpfs populated from the firmware's factory
  defaults; `/dev/configdata` = 64 KiB regular file in place of the identity/licence char device; `/proc`
  over-mounted with a symlink farm plus a regular `/proc/flash_uniqid`; hardware version provisioned with the
  vendor's own tool (`devinfo -s deviceid 60.0.0.0.0.0.0.0`); `syslogd -O /dev/console`; `/tmp/reboot` blocked
  between tests. Every accepted image proceeds into `upgrader_burn_flash`, logging `/dev/mtd0 open failed!` →
  `burn flash failed!` at the flash-open step.

![image](image/4_emulation.png)

![image](image/5_emulation.png)

| Static claim | Dynamic observation |
|---|---|
| Per-partition payload check is a plain XOR-32 | stale value → `partition_checksum_cal:9a07b4b0 checksum:f66ac884`, ID -91 |
| Partition-header and payload checks are enforced | IDs -92 / -91, `Rom check Failed!`, exit 255 |
| No signature step exists after the XOR checks | forged images 4 and 5 pass `rom_upgrade_check`, `Cross-compatible upgrade: hardware_version=60, rom_device_id=60`, `rom_version_cmp:60.11.13.4 …`, then `upgrader_burn_flash` |
| SHA-256 branch is OEM-only | `oem_id: 2` logged for this image, branch not taken |

Raw serial-console logs of runs `r3-tests` and `r4-final`, the guest scripts, and the QEMU command line are in
`emulation_evidence/upgrader_runs/`.

## References

- Firmware URL: https://www.dinstar.com/uploads/IP%20Phone/C%20Series/C60U%20C60UP%20C60U-W%20C60UP-W%20C60U-T%20C60UP-T/x.60.11.13.4/2.60.11.13.4_1797915206.rom
- Firmware ID: B08-19
