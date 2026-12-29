# TSC MF2400 Series (MB4S) — Firmware update has no signature verification, only an additive byte sum

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-494 (Download of Code Without Integrity or Authenticity Check) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | `MB4S_VA2.12A.1_EZD.NEW` in `mf2400_ezd_a2.12a.1_0.zip` (VA2.12A.1 EZD) |
| SHA-256 | `b1d7abf14391eb2da18a3a61c1b8783d89fc3f4598ef3351ba0575a0ca1c0107` (zip), `a34df1449826507bf8a0cd59312bce1c6ea8f3bf4242ec8fcb9ed22382ccf364` (.NEW) |
| Vendor | TSC Auto ID (TSC Printers) |
| Firmware ID | B14-05 |
| Report date | 2026-12-28 |

## CVE Submission Summary

TSC MF2400 Series printers authenticate firmware updates using only a non-cryptographic additive byte sum, with no digital signature or cryptographic hash. An unauthenticated attacker who can submit data to the print channel can therefore install arbitrary persistent firmware. Emulation of the unmodified vendor updater confirmed that a tampered image with recomputed sums is accepted for flashing and boots as working firmware.

- **Affected Product & Firmware**: TSC MF2400 Series (mainboard MB4S, EZ command set), firmware VA2.12A.1 EZD (`MB4S_VA2.12A.1_EZD.NEW` in `mf2400_ezd_a2.12a.1_0.zip`).
- **Vulnerability Type & CWE**: CWE-494 — Download of Code Without Integrity or Authenticity Check (additive checksum only). CVSS 3.1: 8.8 (`CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H`).
- **Vulnerable Component / Function**: `FuseMB4S` update handler at `0x2037C018` and byte-sum routine at `0x2037BF3C` (stream entry `0x2037BFF4`), invoking NAND writer `0x2037C468`.
- **Attack Vector & Preconditions**: Adjacent network access to unauthenticated raw-print (TCP 9100) or LPR (TCP 515) services, or USB print-channel access; no credentials required beyond recomputing the byte sum.
- **Confirmed Impact**: Persistent execution of attacker-controlled firmware, compromise of network traffic and print jobs, and potential permanent device bricking.

## Summary

The MF2400-series printer firmware is delivered as a "Fuse" update image whose 36-byte ASCII header
(`FuseMB4S <Address>,<Length>,<CheckSum>,`) carries a target flash address, a length and a 32-bit
**additive byte sum**. The device-side updater that receives this stream through the printer's data
channel compares that sum with the payload and then programs NAND flash; there is no digital
signature, no MAC, no vendor key and no hash anywhere in the update path. Anyone who can send data to
the print channel (USB, or the network raw-print port TCP 9100 / LPR 515, both unauthenticated) can
therefore re-flash the printer with arbitrary firmware by recomputing one byte sum. This was
confirmed against the vendor's own updater code under emulation: a modified image is accepted and
handed to the NAND writer, and the modified firmware boots and runs in full-system QEMU.

## Vulnerability Details

### Update container (verified against the real file)

| Offset | Size | Content of `MB4S_VA2.12A.1_EZD.NEW` (2,490,404 bytes) |
|---|---|---|
| 0x00 | 36 | ASCII header `FuseMB4S 00100000,00260000,11D37D9F,` = magic + NAND Address + Length + **CheckSum** |
| 0x24 | 4 | LE32 `0x11D379EB` = additive byte sum of bytes [0x2C, 0x2C+clen) |
| 0x28 | 4 | LE32 `0x002591B6` = compressed length (clen) |
| 0x2C | 4 | tag `TS01` |
| 0x30 | clen-4 | LZSS stream (4 KiB ring, 8 LSB-first flags per byte, match 3..18) -> 5,041,448-byte flat ARM image (load address 0x20000000, reset 0x204BF450) |
| 0x2591E2 | 28,226 | zero padding (the 0x260000 bytes after the header are what gets written to NAND at 0x100000) |

The outer CheckSum is `sum8(file[0x24..end])`; the inner word is `sum8(file[0x2C..0x2C+clen])`. Both are
plain byte additions (no key, no avalanche), so the header of the original file is reproducible in
microseconds (`fuse_forge.py info`: both `MATCH`). The file has no signature block (its size is exactly
0x24 + Length).

### Device-side updater (decoded firmware, unmodified code)

Addresses are virtual addresses of the decoded image (`MB4S.bin`, sha256 `418173e0cd3fd63d2db8610806f5312564cb102c1e6a51a710e668188fbd82aa`); file offset = VA - 0x20000000.

- `0x2037BFF4` (file 0x37BFF4) — stream entry: runs an LED-blink wait loop (`0x2037BC70`, polls `0x2032FCA0`), compares the next 9 bytes with
  `"FuseMB4S "` (`0x2037BCCC`, string at 0x2037CFD8) and tail-calls the handler; a mismatch prints ` Fuse Command Error`.
- `0x2037C018` (file 0x37C018) — `FuseMB4S` handler: parses the ASCII fields Address (`0x2037BD18`), Length and
  CheckSum (`0x2037BE24`), only bounds-checks `Length <= state->size - 0x20040`, prints `Receive Data...`,
  reads `Length` raw bytes from the stream into RAM (`0x2037BEC8`, buffer 0x21D47040), calls `0x2037BF3C`,
  compares the result with the header value at `0x2037C0F4-0x2037C0FC` and, on equality, calls the NAND
  writer `0x2037C468(buf, Address, Length, 1, 0)` at `0x2037C130`. A mismatch prints ` Fuse CheckSum Error`
  and spins forever in `b 0x2037BFD4`.
- `0x2037BF3C` (file 0x37BF3C) — the whole "verification": `for (i = 0; i < len; i++) sum += buf[i]; return sum;`
- The same compare exists twice more for sibling entry points (`0x2037C220` in `0x2037C138`, the `FuseDF` variant
  that requires Address 0, and `0x2037CD50` in `0x2037CC6C`, "[Fuse Flash From External Memory]").
- Reachability inside the firmware: the print-job handler `0x20347A00` (the variant returned by `0x20347ED8` when the
  interface-presence flags 1, 2 and (5 or 0) of `0x20313D30` are set) ends with `bl 0x2037BFF4`; the command matcher `0x204B32C0` (one of the
  handlers tried by the loop at `0x204B2D08`) lists the keyword `FuseMB4S` (table entry `0x204B3494`) -> `0x204852C0`,
  which calls `bl 0x2037C018` directly, so the Fuse header can also follow that keyword inside a job.
- Console strings of the updater (file 0x37CDC8-0x37CFDC) enumerate the complete flow — `Fuse Command/Parameter/
  Address/Length/CheckSum Error`, `[Fuse Flash]`, `Receive Data...`, `Device Error`, `Verify Error`, `Write Flash
  Start`, `Skip this bad block`, `Fuse Finish !!!`, `[Fuse Flash From External Memory]`, `No Difference after
  Fuse`, `[Uploading to WiFi module]`, `[SPI] Upgrading Wi-Fi...` — and contain no signature/key/certificate step.
  `Device Error` / `Verify Error` are messages of the NAND programming routine `0x2037C468-0x2037CBE8` (flash-level
  failures, not image authentication). The success tails of both flash routines call `0x2037C25C`, which stores 0xA500000D
  to 0xFFFFFEFF and never returns (apparently the reset that ends the upgrade; not analysed further).

![image](image/1.png)

### Delivery surface

- Vendor procedure (PDF shipped in the zip): Seagull driver -> `Tools / Action / Send File To Printer` -> select the
  `.NEW` file -> the raw bytes travel over the printer's print channel. The updater is triggered by the data itself
  (`FuseMB4S ` magic / keyword), without any authentication command.
- Network: the firmware contains an HTTP server, FTP, SNMP and raw-print/LPR services. In full-system QEMU the
  emulated printer accepted TCP connections on **80, 9100 and 515** and acknowledged a 68-byte `FuseMB4S` stream
  sent to 9100 and a complete LPR job on 515 (see Emulation Verification). No credential is needed for 9100/515.
- Stored-program names `AUTO.NEW` / `AUTO.ALL` (strings at 0x204B3388 / 0x204B3394, referenced by `0x204B3364`) suggest a
  further path in which a stored program containing the `FuseMB4S` keyword is run at power-on (static finding, not exercised).

## Proof of Concept

Scripts are in `poc/` (pure Python standard library; no vendor file is modified in place).

1. Inspect the original image: `python3 fuse_forge.py info MB4S_VA2.12A.1_EZD.NEW` -> both sums `MATCH`.
2. Forge: `python3 fuse_forge.py forge MB4S_VA2.12A.1_EZD.NEW forged.NEW`. The script decodes the LZSS stream, locates the
   12 literal bytes that decode to `Print Server` in the HTTP template at image offset 0x495F1F, replaces them
   with `PWNED B14-05` (file offsets 0x238C45-0x238C51) and recomputes both sums:
   header `11D37D9F` -> `11D37B04`, inner word `11D379EB` -> `11D3781E`. Only 15 bytes of the file differ
   (10 payload + 5 checksum bytes); the decoded firmware changes at 31 bytes.
3. Control: `python3 fuse_forge.py badsum MB4S_VA2.12A.1_EZD.NEW badsum.NEW` applies the same patch but keeps the
   original sums (`MISMATCH`).
4. Deliver `forged.NEW` through the print channel (USB "Send File To Printer", `nc <printer> 9100 < forged.NEW`,
   or an LPR job). Per the updater code the device prints `[Fuse Flash]`, `Receive Data...`, `Write Flash Start`, `Fuse Finish !!!`,
   programs NAND at 0x100000 and then calls the never-returning routine `0x2037C25C` (reset step).
5. A minimal image needs no firmware at all: `FuseMB4S 00100000,00000020,0000099A,` + 32 arbitrary bytes passes the same check.

![image](image/2.png)

## Impact

An unauthenticated adjacent-network attacker (or any user allowed to print) flashes persistent firmware of their
choice: the printer then runs attacker code with full control of its network stack (HTTP, FTP, SNMP, raw print,
Wi-Fi/BLE), can sniff, alter or exfiltrate every label/job sent through it, attack other hosts from a trusted
position, and brick the device. The only effort is recomputing one additive sum. A checksum mismatch parks the
updater in an endless error loop (`b 0x2037BFD4`), so malformed streams are at least a job-level denial of service.

## Suggested Remediation

1. Sign the update image (e.g. ECDSA P-256 or RSA-2048 over a SHA-256 digest of Address, Length and payload) and verify
   the signature in the updater with a public key stored in the boot ROM/one-time-programmable area **before** any NAND
   erase/program; replace the additive sums with a cryptographic digest.
2. Require an authenticated, explicit update command instead of auto-triggering on a `FuseMB4S ` magic/keyword in the
   print stream; do not expose that trigger on unauthenticated services (TCP 9100, LPR, FTP).
3. Add anti-rollback/version binding (model + minimum version inside the signed header) so an image for another board
   or an older vulnerable release cannot be installed.

## Emulation Verification

The firmware is a bare-metal RTOS image (no Linux rootfs). Full-system runs use `qemu-system-arm 10.2.1 -M none,memory-backend=ram -cpu arm926 -m 4G
(reserve=off) -accel tcg,thread=single -device loader,file=MB4S.bin,addr=0x20000000,force-raw=on -d in_asm,...` with the
board peripherals (timer IRQ, EMAC rings, PHY registers) driven from the host via QMP/QTest/gdbstub — no firmware byte
patched. Raw captures are saved in `poc/qemu_captures/` and logs in `poc/*.txt`.

**1. Vendor updater executed under Unicorn ARM (function level, `poc/emu_fuse_unicorn.py`).** The decoded image is loaded
unmodified at 0x20000000 and execution starts in the vendor entry `0x2037BFF4` fed from a file; only peripheral/OS
helpers (stream getchar, puts, LED, two post-check helpers) are stubbed and the NAND writer `0x2037C468` is recorded
instead of programming flash:

| Input stream | computed vs header sum | result |
|---|---|---|
| print-job handler `0x20347A00` + bad-sum 32-byte image | 0000099A vs 0000099C | ` Fuse CheckSum Error`, dead loop 0x2037BFD4 — **rejected** |
| 32 arbitrary bytes, matching sum | 0000099A vs 0000099A | NAND writer called with address 00100000, length 32 — **accepted** |
| genuine `MB4S_VA2.12A.1_EZD.NEW` | 11D37D9F vs 11D37D9F | NAND writer called with 00100000, length 0x260000 — accepted |
| **`forged.NEW`** (tampered firmware, sums fixed) | 11D37B04 vs 11D37B04 | NAND writer called with 00100000, length 0x260000 — **accepted** |
| `badsum.NEW` (same tampering, stale sum) | 11D37BD2 vs 11D37D9F | ` Fuse CheckSum Error`, dead loop — rejected |

Command: `python emu_fuse_unicorn.py MB4S.bin --job --tiny MB4S_VA2.12A.1_EZD.NEW forged.NEW badsum.NEW`

![image](image/3_emulation.png)

**2. Full-system QEMU, genuine and tampered firmware (`poc/emu/run_vm.py lan`).** Both images boot from the ARM reset
vector, run DHCP (10.0.2.15) and answer `GET /` with `HTTP/1.1 200 Ok`, `Server: Printer 5.1.0.0`. The genuine image
serves `<TITLE>MB340 Print Server</TITLE>` (sha256 of the 437-byte response `b1de6613…`, identical across three
runs); the image decoded from `forged.NEW` serves `<TITLE>MB340 PWNED B14-05</TITLE>` — i.e. the attacker-modified
update is working firmware, not just accepted data.

![image](image/4_emulation.png)

**3. Full-system QEMU, network delivery (`poc/emu/send_file.py`).** With host port forwards configured, the live printer completed
the TCP handshake on port 9100, acknowledged a 68-byte `FuseMB4S` stream and closed cleanly; port 515 accepted a
full LPR job (queue and data status 0). The `-d in_asm` trace recorded 107 translated basic blocks beyond the two-request
baseline run. In addition, Unicorn runs started directly at the print-job handler entry (`--job`) confirmed the execution
path from `0x20347A00` into the `FuseMB4S` sum check, where streams with matching sums reached the NAND writer call.

![image](image/5_emulation.png)

## References

- Firmware URL: https://fs.tscprinters.com/system/files/mf2400_ezd_a2.12a.1_0.zip
- Firmware ID: B14-05
- Tools: `poc/fuse_forge.py`, `poc/emu_fuse_unicorn.py`, `poc/emu/*.py`, logs `poc/forge_session.txt`, `poc/unicorn_run.txt`, `poc/qemu_fullsystem_run.txt`
