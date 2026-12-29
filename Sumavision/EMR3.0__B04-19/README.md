# Sumavision EMR3.0 - Unauthenticated TCP:22 update service erases and rewrites NOR firmware, then reboots

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-306 (Missing Authentication for Critical Function); CWE-494 (Download of Code Without Integrity Check) |
| CVSS 3.1 | 8.8 `CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` |
| Affected firmware | EMR3.0_V3.0.3.9.zip (EMR 3.0.3.9, VxWorks 5.5.1, ARM) |
| SHA-256 | 1ec3e81b793223ae13e977737cd3db232643f20f31cd80da992f3493faa6a66e |
| Vendor | Sumavision |
| Firmware ID | B04-19 |
| Report date | 2026-12-28 |

## Summary

The Sumavision EMR3.0 headend router runs a proprietary firmware-update service (`TaskUpdata`, built from `updata.c`) that listens on TCP port 22 and is spawned unconditionally at boot. Any host that can open a TCP connection to the device may send a one-line command header followed by raw image bytes. The service performs no authentication, no signature, hash or CRC check and no peer-address check: it erases the main OS region of the NOR flash, writes the received bytes verbatim and reboots. This gives an unauthenticated attacker persistent control of the device and, just as easily, permanent denial of service.

Attacker model: an attacker with IP connectivity to the management interface of the device (the same Layer-2 segment, or any routed network that can reach the device address). No credentials, no user interaction and no knowledge beyond the device address are required. The protocol is not secret: it is implemented by the vendor update client shipped inside the same firmware package.

## Vulnerability Details

### Affected component

- File: `EMR3.0_V3.0.3.9/VxWorks_V3039/vxWorks` inside the firmware ZIP (ELF32, ARM, little endian, not stripped; `.text` at 0x20181000, file offset 0x138).
- Function: `TaskUpdata` at 0x20193258 (size 0xb98), source file `updata.c` (file symbol in the ELF symbol table).
- Global receive buffer: `bufUpdata` at 0x20293a68 (`.bss`, 0xe0010 bytes).
- Flash driver: `s29glSectorErase` (0x20192f44) and `s29glWrite` (0x20193080), S29GL NOR flash.

### 1. The service is started unconditionally at boot

`usrAppInit` (0x201947c0) calls `taskSpawn("tUpdata", 60, 0, 8192, TaskUpdata, ...)` at 0x20194e78-0x20194e8c. There is no condition on the debug-mode flag that is evaluated earlier in the same function.

![image](image/5.png)

### 2. No authentication after accept()

`socket(AF_INET, SOCK_STREAM, IPPROTO_TCP)` (0x201932e4-0x201932f8) is followed by `bind()` on a `sockaddr_in` with `sin_len = 16`, `sin_family = AF_INET`, `sin_port = 0x1600` (port 22 in network byte order, stored at 0x2019332c-0x20193330) and `sin_addr = 0` (INADDR_ANY), then `listen()` and an `accept()` loop (0x201933b0-0x201933d0). When `accept()` returns a valid descriptor, the code branches directly to the command-header receive at 0x20193500. There is no password, challenge, session token or peer-address check between `accept()` and the flash write. The complete callee list of `TaskUpdata` is `socket, bzero, bind, listen, symFindByName, printf, accept, recv, sscanf, sprintf, strcpy, strlen, send, perror, close, taskDelay, msgQCreate, semBCreate, msgQSend, msgQReceive, semTake, s29glSectorErase, s29glWrite, OSSecGet, Reboot`: no verification routine is called at any point.

![image](image/1.png)

### 3. The only validation is a file-size limit

The first `recv()` (0x20193500-0x20193518) reads up to 0xe0000 bytes into `bufUpdata`, NUL-terminates the data and parses it with `sscanf` against three fixed format strings:

| Target | Header format (address) | Size limit |
|---|---|---|
| Main OS image | `Updata dm642 rom, device : EMR(V3.00), filesize = %d.` (0x20256977) | 0xe0000 = 917504 (0x20193564) |
| ROM loader | `Updata dm642 rom, device : EMR_loader(V3.00), filesize = %d.` (0x202569ad) | 0x3000 = 12288 (0x20193594) |
| Front-panel ARM | `Updata dm642 rom, device : FP_ARM, filesize = %d.` (0x202569ea) | 0xe0000 = 917504 (0x201935c4) |

If the header does not match or the size is out of range, the service prints `File size error!:%d` (0x20256a1c) and closes the connection. A matching header selects the flash base address: 0x10020000 for the main OS image, 0x10000000 for the loader (0x20193748-0x20193760). No hash, checksum, signature or version check is performed on the payload.

![image](image/2.png)

### 4. Received bytes are written verbatim to NOR flash and the device reboots

A `recv()` loop (0x201937ac-0x20193834) accumulates exactly `filesize` bytes into `bufUpdata`. For the main OS image the service then erases seven 128 KiB sectors at 0x10020000 + i * 0x20000 (i = 0..6, 0xE0000 = 917,504 bytes; loop at 0x20193a78-0x20193a94), prints `Start Write flash!`, and copies the buffer to flash half-word by half-word with `s29glWrite(base + off, *(uint16_t *)(bufUpdata + off))` (0x20193c60-0x20193c84). After the last half-word it prints `Updata done! Now Rebooting...` and calls `Reboot()` (0x20193db0-0x20193db8). The front-panel target (`FP_ARM`) forwards the same unauthenticated buffer to the front-panel programming task through `FP_SERIAL_QID` / `FP_UPDATE_SEMID` (0x201938c8-0x20193a28).

![image](image/3.png)

![image](image/4.png)

### 5. The vendor client documents the protocol

The Windows update client shipped in the same package uses exactly this interface. `VxWorks_V3039/onlineupdate.bat` runs:

```bat
onlineupdate vxWorks_romCompress.bin %ip% 22 EMR(V3.00)
```

`onlineupdate.exe` contains the format string `Updata dm642 rom, device : %s, filesize = %d.`, so an attacker only needs the device address and the device-type string. `update.bat` copies `vxWorks_romCompress.bin` to `rom.bin` and sends it with `update.exe`.

### Related observations (not part of this CVE)

- `usrAppInit` registers a fixed loginLib account `sumavision_user` / `b9eb9RQ9ce` in clear text (`loginUserAdd`, 0x20194d88-0x20194d98; strings at 0x2025717d and 0x2025718d). The image contains a `tTelnetd` task name, but `usrAppInit` does not start telnetd, so the runtime exposure of this account was not confirmed statically.
- The FTP server (root `/tffs0`, the flash file system whose modules are loaded by `appInit.txt` at boot) uses a custom login routine `myFtpLoginFun` (0x20193f00). It compares the user name with the literal `target` (0x20256ce4) and the password with the run-time value at `sysPara + 0x11` (0x20292e01, `.bss`), so the password is not a compile-time constant. The boot-time module loader `loadElfFileHeaderCheck` (0x20193fbc) only validates the ELF header (magic, class, `e_machine == 0x28`), so modules uploaded over FTP are executed at the next boot without a signature check. These paths are independent of the TCP:22 service and are noted for completeness.

## Proof of Concept

The following sequence is derived from the disassembly; it was not executed against a device.

1. Open a TCP connection to `<device-ip>:22`.
2. Send the ASCII header `Updata dm642 rom, device : EMR(V3.00), filesize = <N>.` with 1 <= N <= 917504, then wait for the log line `Start receive data!` that the service sends back on the same socket.
3. Send N bytes of the image to be written. The service answers `Receive complete!`, `Start updata!`, `Start Erase flash!`, `Start Write flash!`, `Updata done! Now Rebooting...` and reboots into the supplied image.

`poc/poc_header_only.py` implements steps 1-2 only. It sends the header and prints the reply, then closes the socket without sending any payload, so the device never reaches the erase/write code (its receive loop gets EOF, logs `Receive Error!` and returns to `accept()`). The expected reply, `Start receive data!`, proves that the update command was accepted without any credential.

Notes on the derived protocol:

- The header should arrive in its own TCP segment. The receive loop restarts at offset 0 of `bufUpdata`, so payload bytes delivered in the same `recv()` as the header would be overwritten (inference from the code, not tested).
- The exact header bytes produced by `onlineupdate.exe` were not reverse engineered; `sscanf` ignores any trailing characters after the size.
- Turning the write primitive into code execution requires an image the ROM loader accepts (the format of `vxWorks_romCompress.bin`); the write alone is already sufficient for denial of service.

## Emulation Verification

Dynamic verification was run on the audit host with QEMU 10.2.1 on 2026-12-28. No physical device was involved, and the emulated service only listens inside a private network namespace. The scripts are in `poc/emu/`; this section adds the dynamic evidence to the static "Verification notes" below.

**Emulation level: Level 2, qemu-user component emulation (`user_mode`). Result: partially confirmed.** Level 1 (full-system boot) is not applicable to this firmware. The package holds a monolithic VxWorks 5.5.1 kernel image for a custom AT91SAM9G20 board (`at9g20*` BSP symbols) plus the `/tffs0` module tree, not a Linux root system: `emu_boot_probe.py --rootfs <unpacked>/FTP_V3039` stops with `"outcome": "NoWebDaemon"` (`"UnsupportedArch"` for `VxWorks_V3039/` and for the top-level directory); `qemu-system-arm` has no AT91/SAM9 machine model (booting `vxWorks_romCompress.bin` on `-M versatilepb` and `vxWorks` on `-M realview-eb`, both with `-cpu arm926`, produced no serial output within 15 s); and `qemu-arm -L <dir> <dir>/vxWorks` exits with status 1 without output (also after normalising the ELF-header OSABI and EABI flags in a scratch copy): the file is a bare-metal kernel image (entry 0x20181028), not a Linux program.

**Method.** `poc/emu/vxstub.c` maps the unmodified `VxWorks_V3039/vxWorks` (ELF32, ARM little endian, sha256 `e2e2d014...05a35`) at its link addresses and calls `TaskUpdata` (0x20193258) under `qemu-arm`. The machine code of `TaskUpdata` and the vendor `sscanf`, `sprintf`, `strlen`, `strcpy` and `bzero` run unchanged. Only the 20 pointers to kernel, socket and flash services in the function's literal pool (0x20193df0-0x20193efc) are redirected to the shim, each after a check that the word holds the address of the named vendor symbol. The shim provides a real host TCP socket (the service binds TCP port 22 and the client reaches it over TCP), a RAM model of the NOR flash at 0x10000000 (erase sets a 128 KiB sector to 0xFF, writes program half-words) and a `Reboot()` that dumps the flash. Every service call is logged with the vendor instruction it returns to, and `qemu-arm -d in_asm` records which vendor code QEMU executed.

Commands (run from this directory after unpacking the ZIP into `_work/emu/extracted`; `run_emu.sh` starts the shim and runs the client in the same namespace):

```sh
poc/emu/run_emu.sh full 1 -- python3 poc/emu/emu_client.py update --size 65536   # attacker bytes, not an image
poc/emu/run_emu.sh poc_header 1 -- python3 poc/poc_header_only.py 127.0.0.1 22     # PoC above, unmodified
poc/emu/run_emu.sh neg 2 -- python3 poc/emu/emu_client.py bad "hello" \
    "Updata dm642 rom, device : EMR(V3.00), filesize = 917505."                    # negative control
python3 poc/emu/emu_client.py verify _work/emu/out/full_flash.bin --size 65536
python3 poc/emu/trace_symbols.py _work/emu/extracted/EMR3.0_V3.0.3.9/VxWorks_V3039/vxWorks \
    _work/emu/out/full_inasm.log                                                  # vendor code executed
```

**Observed (real output of these runs).**

- The vendor code binds `0.0.0.0:22` (`sin_port` 22, `INADDR_ANY`) and waits in `accept()`. A new client receives nothing: the first action after `accept()` is the `recv()` of the command header.
- Header only (the PoC above, unmodified): the reply is `Start receive data!`. When the client closes the socket without sending an image, the service answers `Receive Error!`, closes the connection and returns to `accept()`; the flash driver is not called.
- Negative control: `hello` is answered with `File size error!:0` and a header with `filesize = 917505.` with `File size error!:917505`; the connection is closed. The header format and the size limit are the only checks.
- Full flow, 65536 bytes of non-image data sent without any credential: `Start receive data!`, then 7 calls of `s29glSectorErase(0x10020000 + i * 0x20000)` for i = 0..6, 32768 calls of `s29glWrite(0x10020000 + off, ...)`, the message `Updata done! Now Rebooting...`, and `Reboot()` is called (call at 0x20193db8). The flash dump at 0x10020000-0x1002ffff has the same SHA-256 as the payload (`e315984960ed...3fd4d095f`).
- Control runs: the genuine `vxWorks_romCompress.bin` (509,100 bytes) is accepted the same way and written byte-identically (7 erases, 254,550 half-word writes); an `EMR_loader(V3.00)` header makes the service erase the sector at 0x10000000 and write there instead.
- QEMU's translation log of the full run contains 734 distinct vendor instruction words, all 734 identical to the vendor file: `TaskUpdata` (326 of its 742 words) and its vendor libc callees (`sscanf` with `fioScanV`, `scanField`, `scanNum`, `getbuf`; `__mul64`; `strcpy`; `strlen`; `bzero`/`bfill`). No other vendor function was executed, so no code that could verify an image ran.

![image](image/6_emulation.png)

![image](image/7_emulation.png)

**Comparison with the static findings.**

- Confirmed: TCP port 22 on all interfaces; no authentication and no peer check between `accept()` and the flash programming; the file-size limit as the only validation; the received bytes are written to flash verbatim, followed by `Reboot()`; the header-only PoC is non-destructive; the loader header selects the flash base 0x10000000.
- Corrected: the erase loop runs 7 times, not eight times as written under "Vulnerability Details" step 4 and under "Impact". `cmp r7, #7; bge` (0x20193a7c-0x20193a80) leaves the loop at i = 7, so the erased range is 0x10020000-0x100fffff (0xE0000 = 917,504 bytes, exactly the size limit), not 1 MiB.
- Not covered by the emulation: the VxWorks kernel, the real network stack and flash driver, and the actual reboot are replaced by the shim; the boot-time `taskSpawn` of `tUpdata`, the `FP_ARM` branch and the event logger `LOG_AddOneLog` (not part of the kernel image) were not exercised; nothing was tested on a physical device.

## Impact

- Persistent control of the device: the main OS image is replaced by attacker-supplied bytes. With a correctly formatted image the device executes attacker code with full VxWorks kernel privileges on every boot, surviving power cycles and remaining invisible to the vendor update tooling.
- Permanent denial of service: the main-OS erase window (0x10020000-0x100fffff, 0xE0000 = 917,504 bytes) is erased, but only N bytes are written back. If those bytes are not a valid image, the device does not boot its main OS, and the network update service (which runs from that image) is no longer available; recovery then depends on the boot loader path (serial or the `EMR_loader` target), which was not analysed.
- The service binds to INADDR_ANY with no access control, so any host on the management network can flash the device, which makes it a reliable persistence point in a headend environment.

## Suggested Remediation

1. Authenticate the update service: require a challenge-response with per-device credentials before any data is accepted, restrict it to authorised management hosts, and bind it to the management interface only instead of INADDR_ANY.
2. Verify image authenticity before erasing or writing anything: sign firmware images (RSA or ECDSA) and check the signature in the boot loader and again in the update service, with the public key anchored in protected flash; keep a fallback image so a failed update cannot brick the device.
3. Remove fixed credentials and protect the remaining update paths: delete the `sumavision_user` account or give every device a unique password, and apply the same signature check to modules loaded from `/tffs0` and to the serial ISP path.

## Verification notes

All static evidence was re-derived from the firmware archive on the audit host (no device or network activity; dynamic qemu-arm verification was added later - see Emulation Verification).

- Archive SHA-256 recomputed: `1ec3e81b793223ae13e977737cd3db232643f20f31cd80da992f3493faa6a66e` (matches the queue entry).
- `vxWorks` was disassembled with `llvm-objdump 21.1.8`; every literal-pool word was resolved from the file (`.text` file offset 0x138, `.data` file offset 0xd2c48) and annotated with the ELF symbol table. The screenshots show that listing.
- The addresses, format strings and size limits quoted above match the earlier analysis report (`analysis_batch_04/runs/B04-19/report.md`) one by one: port 22 at 0x20193330, `accept` at 0x201933b0, the three format strings, the size checks at 0x20193564 / 0x20193594 / 0x201935c4, the receive loop at 0x201937ac-0x20193834, the erase loop at 0x20193a7c-0x20193a94, the write loop at 0x20193c60-0x20193c84 and `Reboot` at 0x20193db0.
- Differences from the earlier report:
  1. Its statement that the FTP password is the hard-coded string `VENT` (said to sit inside `WTX_EVENT` at 0x20292e01) is not supported by the binary. 0x20292e01 lies in `.bss` and equals `sysPara + 0x11`, a value filled in at run time; the `WTX_EVENT` bytes are at file offset 0x111f39, inside `.debug_info`, which is not a loaded section. The FTP password is therefore unknown from the image and is not used as evidence here.
  2. The fixed loginLib account `sumavision_user` / `b9eb9RQ9ce` is confirmed, but `usrAppInit` does not start telnetd, so it is reported as an observation rather than as an exploitable path.
  3. The command header is read with `recv(fd, bufUpdata, 0xe0000, 0)`; the earlier report described the payload receive loop only.
- Not verified on a live device (dynamic evidence comes from the qemu-arm shim run in Emulation Verification; a real device was not used); also not verified: the exact header bytes produced by `onlineupdate.exe`, the boot-loader recovery path after a bad image, and other EMR3.0 versions.
- CVSS: AV:A assumes the attacker is on the management network or a routed segment that can reach the device address; if the address is reachable without an ACL, AV:N applies and the score is 9.8.

## References

- Firmware URL: https://data.nag.wiki/Sumavision/Software/EMR3.0/3.0.3.x%20%20EMR%20Software/3.0.3.9/EMR3.0_V3.0.3.9.zip
- Firmware ID: B04-19
