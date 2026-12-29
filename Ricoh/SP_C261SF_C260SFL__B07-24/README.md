# Ricoh SP C261SF/C260SFL — Unauthenticated, unsigned firmware update through the raw-print port (attacker-chosen flash write / RAM execution)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-345 (Insufficient Verification of Data Authenticity); CWE-306 (Missing Authentication for a Critical Function); CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 9.8 `CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `259237.zip` → `V1.25/1.25.brn` (application V1.25, boot loader V1.01; Ricoh SP C261SF / C260SFL) |
| SHA-256 | zip `df6449319cc823a8088aee5d9db9a50f32b36fd051af6dcb0aa3f52875676ac2`; `1.25.brn` `535744d36175656b0176559d0d981fa21ec9db0515b4ec40f7ae08f5d22ad72f` |
| Vendor | Ricoh |
| Firmware ID | B07-24 |
| Report date | 2026-12-29 |

## Summary
The printer's host print-data path recognises a firmware image only by the 4-byte magic `1b 2a 6e 10` at the start of the
stream and then enters its update routine (`firmware_Update`). No login, administrator password or "update mode" is
required: a plain TCP connection to the raw-print port 9100 is enough (confirmed in full-system QEMU with the unmodified
firmware). The only integrity check is a 32-bit additive byte sum stored in the image header by the sender, so an attacker
builds a self-consistent image; the unauthenticated header then also supplies the flash address that is erased and
programmed (type `0xD0`) or the RAM address the data is copied to and executed at (type `0xD1`). An attacker with network
access to the printer can therefore replace the boot loader or application, or run code, i.e. take full and persistent
control of the device.

## Vulnerability Details
All addresses are file offsets in the application image (`main.bin`, 23,136,364 bytes, zlib stream at `1.25.brn`+0xA0030,
linked at VA 0) produced with `poc/brn_tool.py extract`.

**Image format.** `1.25.brn` is one 24-byte little-endian header followed by `size` data bytes; it is exactly the stream the
device consumes (verified with `poc/brn_tool.py info`, output in `poc/evidence/static/brn_info.txt`):

| offset | field | vendor value |
|---|---|---|
| +0x00 | magic `1b 2a 6e 10` | `0x106E2A1B` |
| +0x04 | byte 0: type `0xD0` = program flash, `0xD1` = copy to RAM and execute; bytes 1-3 unchecked | `0xD0` |
| +0x08 | 32-bit additive byte sum of all data bytes | `0x4D534E93` = Σ data |
| +0x0C | size of the data | `0x90D4CC` |
| +0x10 | RAM load address (type `0xD1`) | 0 |
| +0x14 | flash target address | `0xF8000000` |

**Entry point: print-data stream, no authentication.** The PJL/host-interface job processor runs a PDL auto-sense state
machine (function `0x30E954`, called from `0x3106D4`). At `0x30F23C`-`0x30F2B8` it compares the stream bytes with the
global at `0x011BF280` (`1b 2a 6e 10`) and on a match calls `firmware_Update` (`0x34C18C`) at `0x30F2CC`. On the network
this path is fed by the raw-print daemon (`RawdTask`, "rawport=9100", console shows `pjlif_UELCmdProc() <--- N bytes`).

![image](image/1_sniffer.png)

`firmware_Update` first calls job/device-state gates only (`0x34A9F8`, `0x3357D4`, `0x34FB50`, `0x299EF8`, `0x2227BC`,
`0x1F7BC0`, `0x1F7C7C`, `0x238390`, `0x343F24`, `ctx+0x80`); none of them inspects a credential, the peer or a setting.

**The only integrity check is an additive sum.** `RDFirmwareData` (`0x34C038`) reads the 24-byte header, allocates
`size+24`, reads the data and calls `ReadFirmwareData` (`0x34BD44`), which sums the data bytes (`0x34BF14`-`0x34BF30`) and
compares the result with header+8 (`0x34BF48`; the complement is accepted at `0x34BF50`). `UpdateFirmware` (`0x48FBE4`)
repeats the same comparison (`0x48FC9C`, `0x48FCA4`). There is no signature, MAC or hash, and nothing on the path calls a
cryptographic primitive (the RSA/certificate code in the image belongs to the HTTPS web stack).

**Attacker-controlled header fields become write/execute parameters.** Type `0xD0` → `FWprogram` (`0x48FACC`):
`bic r0, r8, #0xF8000000` (`0x48FB98`) turns header+20 into the SPI flash offset passed to `SPI_WriteFlash_OverLap`
(`0x35EA88`), whose only bound is `offset+len <= flash size` (16 MiB). Type `0xD1` → `BIOSfirmwareExecute` (`0x48F720`)
copies the data to header+16 with a DMA trampoline and jumps to it (`blx r0` at `0x48FE48`). `FWprogram`'s single extra
rule compares the loader-version record at data+0x58 with flash offset 0x58: if equal only `data[0xA0000:]` is programmed,
otherwise the whole data is programmed at the target.

![image](image/2_update_path.png)

## Proof of Concept
Tools in `poc/` (Python standard library + capstone/unicorn from the server's `iotverify` env); evidence in `poc/evidence/`.

```sh
python3 poc/brn_tool.py info V1.25/1.25.brn                       # header, sums (vendor and forged layout)
python3 poc/brn_tool.py extract V1.25/1.25.brn <dir>             # -> main.bin / loader.bin
python3 poc/brn_tool.py mkpayload payload.bin                    # 4 KiB: marker + loader-version record
# forged image: header (magic, type 0xD0, correct additive sum, size, load 0, target = boot-loader area) + data
python3 poc/brn_tool.py forge B_forged.bin --data payload.bin --target 0xF8000000 --id 0xAA --sum ok
python3 poc/brn_tool.py forge A_bad_checksum.bin --data payload.bin --target 0xF8000000 --id 0xAA --sum bad
```
`B_forged.bin` (4120 bytes) starts with `1b2a6e10 d00000aa a0440a00 00100000 00000000 000000f8` followed by
`"B07-24 FORGED SECTION"`. It is delivered by writing it to the printer's TCP port 9100 and needs no credential; in the
emulator this is done by `bash poc/fullsystem/run_poc.sh <base> 259237.zip 26-forged 0xF8000000 "B_forged:30"`.
(The command was not run against physical hardware.)

## Emulation Verification
**Level 1 — full-system QEMU (confirmed).** The unmodified vendor images (boot loader `V1.01` at `0xF0800040`, flash =
`1.25.brn`) boot in `qemu-system-arm 10.2.1 -M none -cpu arm1176 -accel tcg,thread=single -m 4G` with the TCG peripheral
model of `emulation_evidence/board-22.c` (RAM-backed SPI flash, GMAC rings, timer/IRQ injection). Network: slirp
`restrict=on`, two loopback forwards `127.0.0.1:<p> -> 11.22.33.44:80` and `-> :9100`. The guest boots the vendor loader
("BIOSloadFirmware: decompress 8836276 bytes ... expected cs=4737FAEB", "FW version number: V1.25") up to its services
("Accepting for service http on port 80", "rawport=9100"); a `GET /` probe of the same run returns `HTTP/1.1 200 OK`,
`Server: bsa/1.2` (`poc/evidence/fullsystem_26-forged_accepted/http_get_root.raw`).

PoC run 25-poc (`poc/evidence/fullsystem_25-poc_rejected/`): one TCP connection to the forwarded port 9100, 4120 bytes of
`A_bad_checksum.bin`, no login. Guest console (filtered):

![image](image/3_emulation.png)

PoC run 26-forged (`poc/evidence/fullsystem_26-forged_accepted/`): same VM booted afresh, `B_forged.bin` (correct additive
sum, attacker data, target `0xF8000000`) on port 9100:

![image](image/4_emulation.png)

The device accepted the forged image 2.5 s after the connection, programmed 4096 bytes at flash offset 0 (the boot-loader
area: only 5 of 4096 bytes still equal the vendor image) and reported "Done. No errors / Power cycle to continue /
Fireware Update Complete". `firmware_Update` was entered from the raw-print job without any credential.

**Level 2 — Unicorn, user-mode (confirmed).** `bash poc/run_unicorn.sh <dir>/main.bin V1.25/1.25.brn <out>` executes the
unmodified `firmware_Update` on four streams; only the environment is modelled (stream, malloc, logger, SPI flash holding
the vendor image, OS/arch services) and every modelled call is logged (`poc/evidence/unicorn/*.log`):

![image](image/5_emulation.png)

| Static claim | Dynamic result |
|---|---|
| magic in print data → `firmware_Update`, no authentication | console: `pjlif_UELCmdProc() <--- 4120 bytes` → `RDFirmwareData` → update, via TCP/9100 without login |
| only check = additive byte sum | wrong sum: `ReadFirmwareData: 672989 703266` → `Firmware checksum ERROR ... ignoring!`; correct sum → `Firmware checksum correct` |
| header+20 is the flash target | sector 0x00000 programmed for target 0xF8000000 (QEMU run and Unicorn B), sector 0x20000 for target 0xF8020000 (Unicorn C) |
| type 0xD1 executes header+16 | `PC = 0x02800000` inside the attacker's 64-byte section (Unicorn only) |
| `ReadFirmwareData` logs via the real logger, `UpdateFirmware`/`FWprogram` through an empty stub | same messages appear on the console; stub messages do not |

Not verified: physical hardware; the USB, LPD, IPP and FTP entry points (the package ships `setting.ini` with
`USERID=sysadm`/`PASSWORD=sysadm` and `FwUpdateTool.exe` imports the WinINet FTP API, no crypto API); the PJL
`FWDOWNLOAD`/`NVRAMDOWNLOAD` commands and the boot-loader menu (strings only); type `0xD1` over the network (the peripheral
model lacks the general DMA); the next boot with attacker flash content (the mask ROM is not emulated). The emulated
device reports unrelated peripheral errors (engine, USB, M3 co-processor).

## Impact
An unauthenticated attacker who can reach TCP port 9100 (LAN, WLAN guest network with printer access, VPN/port-forward)
can erase and rewrite any 4 KiB flash sector of the 16 MiB SPI flash, including the boot loader and application, or run
code in RAM: full, persistent control of the printer with access to printed/scanned documents, stored credentials and the
network, or a permanent brick. The update also parks the job thread until power cycle (denial of service).

## Suggested Remediation
1. Sign firmware images (e.g. RSA-3072/ECDSA P-256 over SHA-256 of header and data) and verify the signature with a public
   key stored in the boot loader before programming and again at every boot; reject type `0xD1` over host interfaces.
2. Do not start an update from ordinary print data: require an explicit, administrator-authenticated update session and
   restrict the accepted target range to the application area.
3. Remove the default `sysadm/sysadm` account or force a unique password at first setup.

## References
- Firmware URL: https://support.ricoh.com/w/bb/pub_j/dr_ut_d/4101036/4101036331/V125/5259237/259237.zip
- Firmware ID: B07-24 (earlier analysis: `state/batch_07_reports/B07-24/report.md`)
- PoC and evidence: `poc/brn_tool.py`, `poc/fullsystem/run_poc.sh`, `poc/emu_update_firmware.py`, `poc/run_unicorn.sh`,
  `poc/make_shots.py`, `poc/evidence/`; earlier boot record: `emulation_evidence/README_run.md`

## Verification notes
Everything below was re-derived from the real files (`downloads/batch_07/ricoh/259237.zip`, read-only; hashes above).
Corrections to the earlier analysis report:
1. **Format**: the report described a container plus two sections each verified by the updater with the sums `0x8C32A3`
   / `0x4737FAEB`. The update path checks one additive sum over all 9,491,660 data bytes (`0x4D534E93`, verified); the two
   inner sums belong to the boot-loader load step.
2. **Framing**: `firmware_Update` reads the 24-byte header from the start of the stream (the sniffer consumes nothing), so
   the wire format is the file itself. A first attempt that sent `magic + header` was parsed shifted by the device
   (`Header[0] = 0x106E2A1B`, `Header[4] = 0x006D2A1B`, size = the checksum field) and rejected
   (`poc/evidence/fullsystem_shifted_header/console_excerpt.log`), which is how this was established.
3. **"Fail-soft checksum failure reports success" (issue #2 of the report) is not reachable**: `ReadFirmwareData` rejects a
   wrong sum first (returns -1, state 0x77, console message confirmed in QEMU); the dead branch exists only inside
   `UpdateFirmware`.
4. The report's "prints" in `UpdateFirmware`/`FWprogram` go to `0x1EA690`, an empty stub in this build.
5. Missing from the report: `bl 0x3463B0` at `0x48FC90` (reads a global error code before the sum compare) and the
   `FWprogram` loader-version rule (`0x48FB2C`-`0x48FB88`).
6. The sniffer's caller was not found by the report; it is `0x3106D4`, and reachability from TCP 9100 is now shown dynamically.
7. `NVRAMUPLOAD` is at `0xA8410D` (report: `0xA860D8`); `FWAddress = 0x%x` prints header+16, not header+20.
8. Unchanged and re-verified: magic global `0x11BF280`, the sniffing comparisons, `ReadFirmwareData`/`UpdateFirmware`
   addresses and messages, sum values of both inner images, `setting.ini` content, FTP imports of `FwUpdateTool.exe`.
Environment note: the job ran on the Tsinghua server itself (`ssh Tsinghua` has no alias here); one QEMU VM at a time,
no process left behind, scratch directory removed.
