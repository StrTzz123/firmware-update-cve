# Supermicro X11SPM-F (AST2500 BMC) — the BMC firmware update is never signature-checked: a forged 28-byte `SMCIs_FW` tag unlocks arbitrary SPI-flash writes in the U-Boot KCS update engine

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-347 (Improper Verification of Cryptographic Signature); secondary CWE-345, CWE-306 |
| CVSS 3.1 | 6.4 `CVSS:3.1/AV:L/AC:H/PR:H/UI:N/S:U/C:H/I:H/A:H` (demonstrated host-local KCS path while BMC is held in U-Boot prompt/update mode) |
| Affected firmware | `SMT_X11AST2500_171_20.zip` → `SMT_X11AST2500_171_20.bin` (BMC 1.71.20; U-Boot 2013.01 "Feb 05 2019"; kernel 3.18.0) |
| SHA-256 | zip `1b7ec0693137079dbf67493c58500ab11f139411ef72313662ccc3d071b10b73` |
| SHA-256 | image `888705ca8e6e602fa7eacae7cdc08c8886838c9a15344137ed74470007084152` (33,554,432 bytes) |
| Vendor | Supermicro |
| Firmware ID | B08-23 |
| Report date | 2026-12-28 |

## Summary
Supermicro X11 AST2500 BMC firmware 1.71.20 is written to SPI flash by a Supermicro-specific update engine inside the vendor U-Boot 2013.01 fork (flash `0x27310-0x281dc`). The engine receives the image over the host-facing IPMI KCS interface and, for every block the host sends, erases and writes **the flash address, length and bytes chosen by the host without any signature, digest or MAC check**. Its only integrity gate is a search for the constant pattern `"SMCIs_FW"` plus two fixed bytes (`0x71` at +0x12, `0x17` at +0x1b) in the last 4 KiB of the received data; once it is found, every block is burned (`BURN COMPLETE !!`) and the BMC resets into the new firmware. An attacker with privileged host access (`AV:L/PR:H`, raw I/O-port access to `0xCA2`/`0xCA3`, requiring no BMC credential) when the BMC is held in U-Boot's interactive `readline()` prompt / KCS update state (`AC:H`) can therefore replace the BMC bootloader, kernel, or root filesystem and retain persistent control across resets. This was confirmed in full-system QEMU emulation on the unmodified image: the same transfer is refused with `[error] Cannot find a FW tag.` when one byte of the pattern is wrong, and with a 28-byte forged tag the attacker's blocks are written and used after the reset.

## Vulnerability Details
Offsets below are offsets in `SMT_X11AST2500_171_20.bin`; they are also the link addresses of the U-Boot stage (flash `0x0-0x40000`), which relocates itself to DDR at start-up (runtime = link + 0x9efa4000 in a 512 MiB system).

| Address | Role |
|---|---|
| `0x16ae8-0x16af8` | every U-Boot start: prints `KCS: ready`, calls `kcs_init` (`0x2798c`) |
| `0x1625c-0x1632c` | `readline()` idle loop: `bl kcs_poll` (`0x16284`) and `if (ucBurn) bl 0x28068` (`0x16328`) |
| `0x27f18` / `0x27bc4` | `kcs_poll` (runs the ISR while KCS status bit IBF is set, then dispatches completed messages) / KCS byte state machine (`0x61` WRITE_START, data, `0x62` WRITE_END + last byte) |
| `0x27734` | dispatcher: netFn 0x3E commands `0x14/0x15/0x16/0x17` → `0x27310`, `0x273ec`, `0x2764c`, `0x276ac` |
| `0x27310` | SendBlockInfo: `BurnAddr`, `EraseSize`, `ImageSize` (big-endian), `blk`, `count` — all taken from the host message |
| `0x273ec` | ReceiveFWData: copies the bytes to the DDR staging area `0x81000000 + BurnAddr + off`, then runs the FW-tag scan |
| `0x28068` / `0x27f8c` | burn loop / per block `erase` (`0xdcf4`) + `write` (`0x14d78`) |

**The U-Boot KCS update service has no authentication once U-Boot is in its prompt/update loop (`AC:H`).** `kcs_poll` (`0x27f18`) is called from the `readline()` command-prompt idle loop (`0x1625c-0x1632c`), so the OEM commands (netFn byte `0xF8`, LUN 0) are serviced whenever U-Boot remains at the `ast#` prompt / KCS update mode. Note that `kcs_poll` was **not** shown to run inside the 2-second `bootdelay` countdown loop itself (and a ~50-second multi-block KCS transfer could not complete during a 2-second countdown); in the QEMU PoC, autoboot is interrupted via a space on the BMC serial console (`poc/kcs_burn_poc.py`), whereas in normal host-driven upgrades the BMC Linux stack (`ipmid`, inside the encrypted `buildFS` rootfs and not analysed here) or a recovery-mode trigger must first place the BMC into this U-Boot update state. The dispatcher `0x27734` branches on netFn and command only — no password, session, token or MAC. The host tool `AlUpdate` (`2.08/linux/x64/AlUpdate`) puts exactly these messages on the wire: `[0xF8][0x14][BurnAddr BE][EraseSize BE][ImageSize BE][blk][count]` (`0x407b10`), then streams each block in `0x15` data messages of 49 payload bytes with the flag byte set to 1 on the last message of the block (`0x400dd8-0x400ec6`).

![image](image/2.png)

**The only integrity gate is a constant pattern.** When the last image has been received, `ReceiveFWData` walks backwards through a 4 KiB window of the staging area (0x40 bytes per step) and sets `ucBurn = 1` as soon as it finds `memcmp(p, "SMCIs_FW", 8) == 0 && p[0x12] == 0x71 && p[0x1b] == 0x17` (`0x275cc-0x27600`). No hash, signature or MAC is computed over the image, and nothing binds the pattern to the other blocks being flashed: it need only sit on a `0x40`-byte boundary inside the scanned 4 KiB staging window (`staging + 0x1700000 + ([ctx+0x468] & ~0x3f)` down by `0x1000`, `0x27584-0x275f0`, e.g. flash offset `0x16fffc0`).

![image](image/1.png)

**Everything else comes from the host.** `SendBlockInfo` stores `BurnAddr`/`EraseSize`/`ImageSize` verbatim (no range check, no whitelist). The burn loop (`0x28068`) waits only for `ucBurn`, then erases and writes every descriptor at `0x20000000 + BurnAddr` (flash base) from the staging buffer, prints `BURN COMPLETE !!` and calls `setenv("smcifcheck", "n")` in RAM (`0x281b8-0x281c0`; note that in emulation this transient RAM variable is not persisted to valid env flash before reset, so fresh boot falls back to the default environment `bad CRC, using default environment` with `smcifcheck=y` and `verify=no`, and still boots the modified U-Boot and kernel header); on the following status query (`0x17`) U-Boot prints `Ready to reset BMC...` and resets a few seconds later.

![image](image/3.png)

**No cryptographic verification in the analysed chain.** No RSA/PKCS/X.509/signature/SHA/AES strings and no AES S-box / TEA constants were found in the U-Boot stage, and none of the four host tools (`AlUpdate` x64/x32, `AwUpdate.exe`, `AdUpdate.exe`) contains any RSA/`BN_`/`EVP_`/`PEM_`/SHA256 symbol — although `2.08/ReleaseNote.txt` (2018-10-31) announces "Support updating 32M and 64M RSA-Signed BMC FW." No signature structure was identified in the image; its only marked record is the 28-byte tag at `0x1f2d000`: `SMCIs_FW 01 71 "3c33e780qe58082d0" 17`. The remaining checks are not cryptographic either: the default environment has `verify=no`, so the kernel uImage payload CRC is not checked at boot (the header CRC is a plain CRC32), and the "flag" headers of the rootFS/webpage partitions are, according to the original report, obfuscated with a fixed hard-coded key (`EPTGMK0123456789ABCDEF0123456789abcdef`, string at `0x2b868`; the key string and the `smcifcheck` handling at `0x281b8-0x281c0` were confirmed, the flag check itself was not re-derived). `AlUpdate` performs no verification of its own: it prints `Update package verification failed!` / `Can't downgrade …` only when, after the last message of a block, its transport returns `0xcd` and the response data byte is 1 or 2 (`0x400eff-0x4010a2`); none of the U-Boot handlers for `0x14/0x15/0x16` ever writes such a byte, so this reply can only come from the BMC-Linux side, which was not analysed.

## Proof of Concept
`poc/kcs_burn_poc.py` plays the host-side update tool against the emulated BMC (setup in the next section): it boots the unmodified image, stops U-Boot at its prompt and transfers four blocks in vendor layout through the vendor KCS ISR, then polls the status command.

| blk | BurnAddr | ImageSize | Content sent |
|---|---|---|---|
| 0 | `0x01400000` | `0x10000` | first 64 KiB of the kernel partition; uImage name → `UNSIGNED-UPDATE PoC B08-23`, header CRC recomputed (CRC32), payload CRC left invalid |
| 1 | `0x00020000` | `0x10000` | U-Boot rodata block: banner → `U-Boot 2013.01 (UNSIGNED-UPDATE POC 23)`, `bootdelay=2` → `bootdelay=7` |
| 2 | `0x016F0000` | `0x10000` | filler `0x41`; forged 28-byte tag `SMCIs_FW 01 71 "ATTACKERqFORGED01" 17` at offset `0xFFC0` |
| 3 | `0x01FC0000` | `0x40` | dummy; the burn loop skips it (`Bypass U-Boot env.`) |

1. For each block a `SendBlockInfo` message and `0x15` data messages (93 payload bytes, the maximum the vendor ISR accepts; `AlUpdate` uses 49) are written byte by byte to the KCS port, the last message of a block flagged — 2,120 messages / 207,325 KCS byte writes in about 50 s.
2. The last message makes the vendor code find the tag: `ReceiveFWData: ucBurn=1 !!`; the idle loop immediately runs the burn loop (`FW UPDATE ING: … dw_BurnAddr=0x1400000 / 0x20000 / 0x16f0000 … BURN COMPLETE !!`).
3. The status command returns completion `0x00`, progress `100 %`; U-Boot prints `Ready to reset BMC...` and the BMC resets. The tampered bootloader and kernel header are now in use (screenshot 5).
4. Negative control: the identical session with the first byte of the pattern changed (`XMCIs_FW...`) logs the four `SendBlockInfo` descriptors, `[error] Cannot find a FW tag.`, and `ReceiveFWData: ucBurn=0 !!` (screenshot 4), while status completion `0xcc` and the unchanged flash diff (apart from U-Boot's own boot-time writes) are recorded in `poc/evidence/sessions_summary.json` and `poc/evidence/flash_diff.txt`.

![image](image/5_emulation.png)

## Emulation Verification
- **Level / target**: full-system. QEMU 10.2.1 `-M ast2500-evb` (ARM1176, 512 MiB, `mx25l25635e` SPI flash) boots the unmodified 32 MiB image; the vendor U-Boot reaches `ast#` after 3.5 s and the vendor kernel starts. The generic rootfs harness (`emu_boot_probe.py`) does not apply — the sample is a complete SPI-flash image for the ASPEED SoC whose rootFS/webpage partitions are in Supermicro's encrypted buildFS format — so QEMU's aspeed machine was used directly.
- **Command** (scratch copy of the image): `qemu-system-arm -M ast2500-evb -m 512 -display none -monitor none -no-reboot -drive file=flash.bin,format=raw,if=mtd -serial tcp:127.0.0.1:<p1>,server=on,wait=off -S -gdb tcp:127.0.0.1:<p2>,server=on,wait=off`, then `python poc/kcs_burn_poc.py <workdir> SMT_X11AST2500_171_20.bin control,attack wire`.
- **Host link**: QEMU models the BMC side of the KCS channel (`aspeed.lpc`: a read of `IDR1` 0x1E789024 clears IBF in `STR1` 0x1E78903C) but has no host. For every host write to I/O port `0xCA2`/`0xCA3` the PoC stops the VM at the `kcs_poll` entry (hardware breakpoint), sets `IDR1` = byte and `STR1` = IBF (+ CD for command writes), steps over the breakpoint and lets one poll iteration run. The unmodified vendor ISR consumes each byte and its state machine assembles the messages (`poc/evidence/kcs_trace.txt`); no vendor instruction or data is patched.
- **Observed** (verbatim serial output in `poc/evidence/*_console.log`, flash comparison in `poc/evidence/flash_diff.txt`):

| Static finding | Observed in emulation |
|---|---|
| OEM commands reach the update handlers with no credential | `[kcs0] [image N] uiBurnAddr 0x…, blk:4` printed for all four `SendBlockInfo` messages; the ISR trace shows the vendor state machine filling the buffer |
| Burn address and size are host-controlled | `FW UPDATE ING: dw_ImageSize=0x10000, dw_BurnAddr=0x1400000, … flash_base=20000000` (likewise `0x20000`, `0x16f0000`) |
| Only the constant pattern gates the burn | control: `[error] Cannot find a FW tag.` / `ReceiveFWData: ucBurn=0 !!`, status `0xcc`, flash unchanged apart from U-Boot's own boot-time writes; attack: `ucBurn=1`, `BURN COMPLETE !!`, status `0x00` / `100 %` |
| The written bytes are exactly the attacker's | flash diff attack vs control: pages `0x2a000`, `0x1400000`, `0x16f0000-0x1700000` (plus the env page U-Boot saves itself); forged tag at `0x16fffc0`; 34 bytes differ in the kernel block, 23 in the U-Boot block |
| Tampered firmware is used at the next boot | `U-Boot 2013.01 (UNSIGNED-UPDATE POC 23)`, countdown starts at `7`; `iminfo 1400000` → `Image Name: UNSIGNED-UPDATE PoC B08-23`, `Verifying Checksum ... Bad Data CRC`; `boot` → `Starting kernel … Linux version 3.18.0` with no checksum step (`verify=no`) |

![image](image/4_emulation.png)

- **Not covered**: the KCS READ phase (status bytes were read from the U-Boot context, not over the wire), real hardware timing, and the Web/LAN path through the BMC's Linux daemon (`ipmid`, inside the encrypted rootFS partition, not analysed). The recovery-mode path is a static finding. In one running QEMU session, `md.b 1400000` still showed the old kernel header after the burn (the flash file and a fresh boot show the new one), so all post-burn evidence comes from a fresh boot of the resulting flash image.

## Impact
An attacker who meets the precondition gets arbitrary, persistent code execution in the BMC: bootloader, kernel and root file system can all be replaced (the PoC changed the bootloader and the kernel image header; any other block is written the same way). Such a compromise survives BMC resets and power cycles, is reinstalled by any later "update" done with the same mechanism, and sits below the host OS: the BMC controls host power, virtual media and boot devices, sees KVM and serial-console traffic (including credentials typed on the host console), holds the IPMI user database and can forge sensor data. The same primitive can brick the device for good (the bootloader block is writable). Preconditions for the demonstrated path (`6.4` `CVSS:3.1/AV:L/AC:H/PR:H/UI:N/S:U/C:H/I:H/A:H`; `7.5` if modeling the host-to-BMC processor boundary as `S:C`): (1) privileged host execution (`AV:L/PR:H`, ring-0 or `CAP_SYS_RAWIO` access to KCS ports `0xCA2`/`0xCA3`, requiring no BMC credential), and (2) the BMC remaining in U-Boot's `readline()` prompt / KCS update mode (`AC:H`) for the ~50 s transfer (achieved in the QEMU PoC by interrupting autoboot on the BMC serial console; whether a host-only attacker without BMC credentials or serial access can force U-Boot to stay in update mode via `ipmid` or recovery triggers was not verified because the encrypted BMC Linux `buildFS` rootfs was not unpacked). Similarly, whether the BMC Linux Web/RMCP+ path (`AlUpdate -i lan`) performs any pre-reboot check before handing off to U-Boot is unknown and not claimed here.

## Suggested Remediation
1. Verify a digital signature (RSA-3072 or ECDSA P-256+) over a digest of the **complete image and its block descriptors**, with a public key stored in immutable ROM (hardware root of trust), in the component that programs the flash *and* in the component that boots — before the first erase. Replace the constant tag by that signature.
2. Lock the update interface down: accept update commands only in an explicit update mode entered by an authenticated principal, validate `BurnAddr`/`EraseSize`/`ImageSize` against a fixed partition table, and hardware-write-protect the bootloader region.
3. Make the existing checks meaningful: ship `verify=yes`, add anti-rollback with a monotonic version counter, and remove the fixed-key "flag" obfuscation and the `smcifcheck` bypass.

## References
- Firmware URL: https://wdl.supermicro.com/wdl/Bios/softfiles/12076/SMT_X11AST2500_171_20.zip
- Firmware ID: B08-23 (`downloads/batch_08/supermicro/SMT_X11AST2500_171_20.zip`); update tools and `ReleaseNote.txt` in its `2.08/` directory
- QEMU 10.2.1 `hw/misc/aspeed_lpc.c` — model of the KCS registers used for the emulation: https://github.com/qemu/qemu/blob/v10.2.1/hw/misc/aspeed_lpc.c
- Static analysis this report re-verified: `analysis_batch_08/runs/B08-23/report.md`, `verdict.json`

## Verification notes
Re-verified against the real image (capstone disassembly of `0x16230-0x16350`, `0x16a40-0x16d40`, `0x27310-0x28300`, AlUpdate `0x400917-0x4010c0` / `0x407b10` / `0x407c40`; `printenv`, `md.b`, `iminfo` on the emulated device) and by the two emulated sessions. The verdict VERIFY_BYPASS stands; differences from the original report:
1. FW tag: the report saw "two layouts" (flash `0x71@+9`, `0x17@+0x1c` vs code `+0x12`/`+0x1b`). The tag at `0x1f2d000` is `SMCIs_FW 01 71 "3c33e780qe58082d0" 17` — `[+0x12]` is the letter `q` (0x71) and `[+0x1b]` is 0x17, so the shipped tag satisfies the receive-path check exactly; the string is 17 characters, not 18.
2. Wire encoding of `BurnAddr`/`EraseSize`/`ImageSize` is big-endian (unstated in the report); confirmed by the live parser (`uiBurnAddr 0x01400000`).
3. `cmd 0x16` does not start the burn. The idle loop calls the burn loop as soon as `ucBurn` is set (`0x16318-0x16328`); `0x16` only prepares a canned reply.
4. If the last descriptor does not target `0x1fc0000`, block 0 is skipped instead of the env block (`Bypass U-Boot env.`, `0x280c0-0x28178`); a data message's byte [4] must be 1 only on the last message of an image, otherwise the completed-image counter never equals `count` and the tag scan is not reached.
5. `verify=no` does **not** disable the uImage header CRC: `bootm` stops with `Bad Header Checksum` when `ih_hcrc` is wrong (observed). Only the payload CRC step (`Verifying Checksum ...`) is skipped; both are plain CRC32 values an attacker recomputes.
6. U-Boot is not XIP at 0x0 at run time: it relocates itself to DDR (offset 0x9efa4000 in the emulated 512 MiB system); flash offsets remain valid as link addresses.
7. Issue 3 of the report ("pre-reset package verification is only a 49-byte metadata check") rests on a misread: `0x400dd8-0x400ec6` is the image transfer itself — per block one `SendBlockInfo`, then `0x15` messages holding a flag byte plus 49 file bytes, flag = 1 on the last message. The `verification failed` / `downgrade` strings are evaluated at `0x401069-0x4010a2` (response data byte 1 / 2, any other value = "not compatible") only when the transport returns `0xcd` after the last message of a block; U-Boot's `0x14/0x15/0x16` handlers never produce such a response, so its origin (BMC Linux) is unknown.
8. New observation: a few seconds after `Ready to reset BMC...` the BMC resets by itself (U-Boot prints dots until `resetting ...`).
Not verified: the BMC Linux side (Web CGI, `ipmid` OEM handler) because the rootFS partition is not extractable; the recovery-mode flow; real hardware.
