# KEBA KeContact P30 (a-/b-/c-/e-series) — UDP 7090 Service Console Gates Undocumented Commands (`setboot`, `upd`, ...) Behind a Predictable Uptime-Derived Code (`sf 7099`)

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 (Missing Authentication for Critical Function) |
| CVSS 3.1 | 4.3 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:N/I:L/A:N` (verified unauthenticated `sf 7099` privilege unlock + `setboot`/`upd` state & frame injection; higher only if hardware confirms reboot/DoS or unsigned bootloader TFTP flashing) |
| Affected firmware | `KeContact P30 3.11.84.zip` (PDC application v3.11.84, build `260302-082343`) |
| SHA-256 | `d23abb0e6076fe7a476655b6b55bf0a1a57f6f329d3de51def35525d7fdf6417` |
| Vendor | KEBA |
| Firmware ID | B07-01 |
| Report date | 2026-12-28 |

## Summary

The KeContact P30 3.11.84 update archive ships a bare-metal TI TM4C129 (ARM Cortex-M4F) application image (`firmware.bin`, linked at flash `0x10000`) plus Windows host flashing utilities (`e2flash.exe`, `p30flash.cmd`). Static disassembly and function-level Unicorn Cortex-M4F emulation of the unmodified application image show that KEBA's "TCH" UDP console (port `7090`, RAM constant `0x20036ab8`) registers undocumented service commands (`setboot`, `upd`, `unlock`, `pw`, `pr`, `table`, `setip`, `setmask`, `setntp`, `calib`, `sign`, `crypt`, `rfid`) alongside public charging commands (`report`, `curr`, ...).

In the after-reset state, `console_process()` (`0x3a960`) gates non-whitelisted service commands behind a privileged-mode flag at `0x200364e4`. However, the whitelisted public command `sf 7099 <n>` (`0x3bf38–0x3bf92`) sets `0x200364e4 := 1` without credentials, session binding or lock-out whenever `<n>` matches `(uptime_ms / 10000) % 1000 + 2` (only 1,000 possible values, changing every 10 s). In a **two-stage unauthenticated UDP sequence**, a LAN-adjacent attacker can therefore unlock privileged mode via `sf 7099 <code>` and invoke:
- `setboot 1` (`0x3f896`), which sets `0x20032bb4 := 1`, parameter `0xf3c`, and command slot `7/9 := 1` (observable as `"setBoot": 1` in `report 1`); and
- `upd 4 <comp> <block><hex>` (`0x3f2c0`), which decodes up to 52 attacker-supplied bytes into update frame `0x20032100` and forwards them to internal component writer `0x43a78` with only a sequential block-counter check (no digest or signature in the application handler).

Because the flash `0x00000–0x0FFFF` bootloader is **not included** in the firmware archive, whether command slot `7/9` forces an immediate reboot into the Ethernet bootloader and whether the device-side bootloader accepts unsigned BOOTP/TFTP images (or enforces an unknown check such as the 32-byte `firmware.chk` on USB) could not be verified (`status: partially_confirmed`).

## Vulnerability Details

### Package layout

| File | Size | Note |
|---|---|---|
| `KEBA_P30_USB_3.11.84/firmware.bin` | 411,510 | raw Cortex-M4F application image, sha256 `a396d862…c21a9` (flash `0x10000+`; bootloader `0x0–0xFFFF` not shipped) |
| `KEBA_P30_ETH_3.11.84/kec_pdc-v3.11.84.bin` | 411,510 | byte-identical to `firmware.bin` |
| `KEBA_P30_USB_3.11.84/firmware.chk` | 32 | USB checksum/verification file (`ffd40298…a059`), algorithm implemented in unshipped bootloader |
| `KEBA_P30_USB_3.11.84/firmware.txt` | 32 | ASCII `KEBA P30 v 3.11.84 (260302-08234` |
| `KEBA_P30_ETH_3.11.84/e2flash.exe` (= `e2flash16.exe`) | 36,864 | "KEBA Ethernet Boot Loader Download Utility v16" |
| `KEBA_P30_ETH_3.11.84/e2flash15.exe` | 36,864 | older host tool variant (v15), not inspected |
| `KEBA_P30_ETH_3.11.84/p30flash.cmd`, `README.TXT` | | host batch wrapper and usage guide |

The application image starts with a Cortex-M vector table (initial SP `0x20036dc0`, reset handler `0x0006978d`), linked at flash `0x10000` (**VA = file offset + 0x10000**). The identity block at file offset `0x280` holds magic `34 12 ba ce` (`0xCEBA1234`), version bytes `00 00 03 0b` (`3.11`), `KEBA P30 v 3.11.84 (260302-08234` and `0x00064770` (file size minus 6-byte trailer `44 33 22 11 0a 30`), with no embedded signature envelope in `firmware.bin`.

### The service console command table and weak `sf 7099` privilege gate

At file offset `0x53768` (flash VA `0x73768`, relocated at startup by scatter loader `0x69b80` to RAM `0x20035bf0`), the image defines 51 12-byte `{name_ptr, handler_ptr, help_ptr}` command entries; reply prefixes `TCH-OK ` / `TCH-ERR` reside at flash VA `0x6d3e0` / `0x6d3e8` (RAM `0x200364ec`), and the UDP console port constant initialized in RAM at `0x20036ab8` is `7090` (note: immediate constants `#0x1bb2`/`#0x1bb3`/`#0x1bbb` — 7090/7091/7099 — inside `0x3b916..0x3f1e2` are `sf` sub-command numbers in jump table `0x3c014`, not socket port bindings).

| Command | Handler VA | Help text | Verified scope |
|---|---|---|---|
| `sf` | `0x3b8f8` (`7099` @ `0x3bf38`) | sf cmd | **Verified:** whitelisted before unlock; `sf 7099 <code>` toggles privileged flag `0x200364e4` when `code == (uptime_ms/10000)%1000 + 2` |
| `setboot` | `0x3f896` | setBoot | **Verified:** gated by `0x200364e4`; checks only `argc == 2`, writes `0x20032bb4`, param `0xf3c`, and command slot `7/9` |
| `upd` | `0x3f2c0` | upd cmd | **Verified:** gated by `0x200364e4`; sub-commands `1..4` frame up to 52 bytes into `0x20032100` → `0x43a78` without digest/signature |
| `pw` / `pr` / `table` | `0x3b5e0` / `0x3b4f0` / `0x3b754` | Port write / Port read / Port table | Registered (`pw 1 2` returns `TCH-ERR:: wrong parameter count`; handler internals not further analysed) |
| `unlock` / `calib` | `0x3f568` / `0x3dbf0` | unlock / calib | Registered (handler bodies not analysed) |
| `setip` / `setmask` / `setntp` | `0x3f674` / `0x3f83c` | setip / setmask / setntp | Registered (handler bodies not analysed) |
| `sign` / `crypt` | `0x3edd4` / `0x3f00c` | sign cmd / crypt cmd | SLAC test entry points (not part of firmware update verification) |

![image](image/1.png)

### Two-stage `sf 7099` → `setboot` flow

`setboot` (`0x3f896`, file `0x2f896`, 31 instructions) is **not** reachable with a single datagram from the reset state because `console_process()` (`0x3aa28`) silently drops non-whitelisted commands while `*(u8*)0x200364e4 == 0`. However, `sf ` is whitelisted, and `sf 7099 <n>` (`0x3bf38–0x3bf92`) sets `0x200364e4 := 1` as soon as `<n>` matches `(uptime_ms / 10000) % 1000 + 2` (read from tick counter `0x200368c0`, with no rate limit or lock-out). Once `0x200364e4 == 1`, `setboot 1` checks only `argc == 2`, converts `argv[1]` with `strtol` (`0x553e8`), stores `1` at `0x20032bb4`, updates parameter `0xf3c` (`0x40562`), writes value `1` into command slot `7/9` via `0x12b40`, and replies `TCH-OK :done`. The consumer of command slot `7/9` (inferred from `setBoot` and string `BOOTLOADER : %x` at file `0xbfe8` to request entry into the bootloader on reset) was not traced dynamically.

![image](image/2.png)

### `upd` — internal component block framing without digest verification

`upd` (`0x3f2c0`, file `0x2f2c0`, gated by `0x200364e4 == 1`) parses sub-command `1..4` from `argv[1]`:
1. `upd 1 <comp>` — stores component id, polls status (`0x438c8`), resets 16-bit expected block counter `0x200364e0 := 0`, and logs `UpdInit: %x SECURE` (`0x3f620`, no cryptographic call in handler).
2. `upd 2 <comp> <hex>` — hex-decodes `argv[3]` (`0x4081c`), clamps length to `0x34` (52) bytes, copies `{len, data}` into `0x20032100`, and calls `0x43a78`.
3. `upd 3 <comp>` — logs `UpdComplete: %x` (`0x3f654`).
4. `upd 4 <comp> <block><hex>` — reads a 4-hex-digit 16-bit block number followed by hex payload from `argv[3]`. If `block != counter + 1`, the write to `0x43a78` is skipped and the reply formats stale values (whereas `invalid update block number: %u` at `0x3f800` is an internal log path); if `block == counter + 1`, up to 52 decoded bytes are placed in `0x20032100` and passed to `0x43a78` → bus routine `0x4407a`, incrementing the counter without any hash, CRC, MAC or signature check in the application handler. (Whether the downstream hardware component on the bus performs its own verification is unknown.)

![image](image/3.png)

### Host flashing utilities vs. unshipped device bootloader (`0x0–0xFFFF`)

- **Host utilities (`KEBA_P30_ETH_3.11.84/`):** `e2flash.exe` (v16, PE32) imports only `KERNEL32.dll`, `MSVCRT.dll`, `WS2_32.dll`, `WSOCK32.dll` (0 hits in strings for common hash/signature names; its `Verifying ...` strings refer to BOOTP/TFTP packet checks), and `p30flash.cmd:140–168` checks only `FINDSTR /C:"KEBA P20"` / `FINDSTR /C:"KEBA P30"` to select ports `-p2` (BOOTP 55167 / TFTP 55169).
- **Important boundary:** absence of signature wrapping in the Windows host tool does **not** prove what the device-side bootloader (`0x00000–0x0FFFF`, omitted from the update zip) verifies before erasing/writing flash, nor how the bootloader computes the 32-byte `firmware.chk` file (`ffd40298…a059`) shipped in the USB folder. Bootloader acceptance of modified firmware therefore remains **unverified**.

![image](image/5.png)

![image](image/4.png)

## Static & Dynamic Verification Outline

Static inspection of the command table (read-only, no device contacted):

```sh
unzip "KeContact P30 3.11.84.zip" -d work
sha256sum "work/KeContact P30 3.11.84/KEBA_P30_USB_3.11.84/firmware.bin"
# a396d862f54c7cfaa3cc644081c799c6fed2505d8d800b5d2240f9e4f29c21a9
python3 poc/dump_cmdtable.py "work/KeContact P30 3.11.84/KEBA_P30_USB_3.11.84/firmware.bin" 73768
# 51 entries; setboot -> 0x3f897, upd -> 0x3f2c1
```

Two-stage UDP console sequence verified in Unicorn emulation (`poc/keba_console_emu.py`):
1. Send `sf 7099 <code>` to UDP port `7090` (enumerating at most 1,000 values `(uptime_ms / 10000) % 1000 + 2`; `sf 7099 2` when tick counter is `0`) → unlocks `privileged = 1` (`0x200364e4`) and replies `Hi tch` / `TCH-OK :done`.
2. With `privileged == 1`, send `setboot 1` → sets `setBoot = 1` and command slot `7/9 = 1` (`TCH-OK :done`), or send `upd 4 0 0001<hex>` → populates update frame `0x20032100` and invokes `0x43a78`. (Subsequent reboot into the bootloader and BOOTP/TFTP image acceptance depend on the unshipped `0x0–0xFFFF` bootloader and were **not** verified.)

## Emulation Verification

Dynamic verification was performed on the unmodified application image (`a396d862…c21a9`) using Unicorn 2.1.4 (`Cortex-M4F` core model, `emulation.level: user_mode`, `emulation.status: partially_confirmed`). Full-system `qemu-system-arm` boot on `-M mps2-an386` / `-M mps3-an547` lacks TI TM4C129 peripherals and faults immediately (`poc/qemu_fullboot_attempt.txt`).

In `poc/keba_console_emu.py`, `firmware.bin` is mapped unmodified at `0x00010000` (with unshipped bootloader `0x0–0xFFFF` zeroed), the firmware's own reset scatter loader (`0x69b80`) initializes SRAM (`0x20000000+256K`), and for each input datagram (`keba_console_emu.py:328–329`) the harness invokes the lwIP `udp_recv` callback `UDP_CB` (`0x670ac`) followed directly by `CONSOLE_PROCESS` (`0x3a960`, the function scheduled by main task loop `0x158e4`):

```
lwIP recv callback 0x670ac(arg, pcb, p, addr, port) -> cmd_submit() 0x3a91c -> console_process() 0x3a960
   -> dispatch() 0x698fc (strcmp loop over RAM command table 0x20035bf0) -> handler(argc, argv)
   -> reply text -> console_send() 0x670da      [reply text captured at entry]
```

Reproduce from the report directory after unpacking `firmware.bin`:

```sh
python3 -I poc/keba_console_emu.py "work/KeContact P30 3.11.84/KEBA_P30_USB_3.11.84/firmware.bin" --script poc/emu_script.txt
```

Observed (sender `192.168.1.123` → UDP `7090`; raw captures in `poc/emu_output.txt` and `poc/emu_output_report.txt`):

| # | Datagram payload | Path executed by the firmware | Reply text | State after |
|---|---|---|---|---|
| 1 | `setboot 1` | dropped at `0x3aa28` (`privileged == 0`) | none | slot `7/9 = 0` |
| 2 | `sf 7099 7` | `sf` whitelisted; expected code `2` ≠ `7` | `TCH-OK :done` | `privileged = 0` |
| 3 | `setboot 1` | dropped again | none | slot `7/9 = 0` |
| 4 | `sf 7099 2` | `2 == 2` → sets `0x200364e4 := 1` | `Hi tch`, `TCH-OK :done` | **`privileged = 1`** |
| 5 | `setboot 1` | dispatched → `0x3f896` (`argc == 2`) → writes slot `7/9` | `TCH-OK :done` | **slot `7/9 = 1`** (`report 1` shows `"setBoot": 1`) |
| 6 | `pw 1 2` | dispatched → `0x3b5e0` | `TCH-ERR:: wrong parameter count` | — |
| 7 | `upd 5` | dispatched → `0x3f2c0` | `TCH-ERR:unknown command` | — |
| 8 | `upd 4 0 0002…` | sequence mismatch (`0 + 1 != 2`) → write skipped | `UpdWrite: 0 : written 2 bytes, block #0` (stale) | frame untouched |
| 9 | `upd 4 0 0001…` (18 B) | hex-decoded from `argv[3]`, copied to `0x20032100`, passed to `0x43a78` | `UpdWrite: 1003000b : written 18 bytes, block #0` | **`frame.len = 18`, attacker bytes staged** |

![image](image/6_emulation.png)

![image](image/7_emulation.png)

**Not verified dynamically:** the consumer of command slot `7/9` (actual reset into the bootloader), the unshipped `0x0–0xFFFF` bootloader (BOOTP/TFTP flashing and `firmware.chk` verification), the bus peripheral behind `0x43a78` (status `0x1003000b` comes from the MMIO stub), wire transmission inside `console_send()` (`0x20036ab4` requires full lwIP init), and the unanalysed handlers (`pw`, `pr`, `table`, `unlock`, `setip`, `setmask`, `setntp`, `calib`).

## Impact

On the same L2 network (`AV:A`), an unauthenticated attacker (`PR:N/UI:N`) can enumerate the 1,000-value uptime code (`sf 7099`, `AC:L`) to bypass the UDP 7090 service-console gate and gain unauthorized access to undocumented privileged handlers — directly confirmed to allow modifying internal boot-selection state (`setBoot := 1`, command slot `7/9 := 1`) and injecting unverified 52-byte update frames into `0x43a78` (`I:L`, scored conservatively as `4.3` `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:N/I:L/A:N` based strictly on demonstrated primitives). If physical hardware confirms that command slot `7/9` forces a charger reset/outage (`A:L`/`A:H`) or that the unshipped `0x0–0xFFFF` bootloader accepts unsigned TFTP images (`C:H/I:H/A:H`), real-device severity increases accordingly.

## Suggested Remediation

1. Replace the uptime-derived `sf 7099` gate with strong cryptographic authentication (or disable undocumented service commands `setboot`, `upd`, `pw`, `pr`, `unlock`, `setip`, `calib` in production builds) and enforce rate limiting / lock-out.
2. Ensure both the application's internal component updater (`upd`) and the `0x0–0xFFFF` bootloader verify asymmetric cryptographic signatures (e.g. Ed25519/ECDSA) against an immutable hardware-rooted public key before flashing or booting.

## Verification notes

Re-verified against `KeContact P30 3.11.84.zip` (`d23abb0e…f6417`) and `firmware.bin` (`a396d862…c21a9`) via static Thumb-2 disassembly (`llvm-objdump`) and Unicorn Cortex-M4F execution (`poc/keba_console_emu.py`):
1. **RAM relocation & UDP dispatch traced:** scatter loader `0x69b80` copies the 51-entry command table from flash VA `0x73768` to RAM `0x20035bf0` and initializes UDP port constant `0x20036ab8 = 7090`; Unicorn execution confirmed the full chain `0x670ac` → `0x3a91c` (`cmd_submit`) → `0x3a960` (`console_process`) → `0x698fc` (`dispatch`).
2. **Corrections vs. initial static pass & `analysis_batch_07/runs/B07-01/report.md`:**
   - Service commands are gated by `0x200364e4` (`privileged` flag, `0` after reset), requiring the whitelisted `sf 7099 <code>` step first rather than a single datagram.
   - `movw r1, #0x1bb2` / `#0x1bb3` / `#0x1bbb` (`0x3b916..0x3f1e2`) are `sf` sub-command numbers in jump table `0x3c014`, not UDP socket bind ports.
   - `upd` clamps per-block payload length to `0x34` (52) bytes (not `0x200`), reads hex data from `argv[3]` (`upd 4 <comp> <block><data>`), and skips out-of-sequence writes while returning stale counters.
   - In `setboot` (`0x3f896`), `bl 0x12b40` is at `0x3f8de` (writing command slot `7/9`, not executing a direct reset).
3. **Unverified:** `0x0–0xFFFF` bootloader code (TFTP write validation, `firmware.chk` algorithm, anti-rollback), slot `7/9` consumer, bus target of `0x43a78`, `e2flash15.exe`, and unanalysed service handlers (`pw`, `pr`, `table`, `unlock`, `setip`, `calib`).

## References

- Firmware URL: https://dataspace.keba.com/public/download-shares/JguHHJ8DV2C9d9QBzs8qRwRri1s5uHJ6
- Firmware ID: B07-01
