# PoC — unsigned KCS firmware update in Supermicro X11 AST2500 BMC firmware 1.71.20 (B08-23)

Full-system emulation of the unmodified 32 MiB image on QEMU's `ast2500-evb` machine, plus a host-side
client that drives the vendor U-Boot KCS update engine exactly like Supermicro's `AlUpdate` does.

## Requirements
- `qemu-system-arm` 10.2.1 (`-M ast2500-evb`; its `aspeed.lpc` device models the BMC side of the KCS channel)
- Python 3, standard library only (`static/` additionally needs `capstone`); screenshots need `tools/shot/shot.py`
- the unmodified `SMT_X11AST2500_171_20.bin` (sha256 `888705ca8e6e602fa7eacae7cdc08c8886838c9a15344137ed74470007084152`)
- everything stays on the local host: the VM's serial port and gdbstub listen on 127.0.0.1 only

## Reproduce
```sh
unzip SMT_X11AST2500_171_20.zip                         # SMT_X11AST2500_171_20.bin + 2.08/ tools
cd <this report directory>
python3 poc/kcs_burn_poc.py /tmp/b08_23_work SMT_X11AST2500_171_20.bin control,attack wire
```
About 2.5 minutes per session, one VM at a time; the PoC terminates its VM and leaves no process behind.

1. A scratch copy of the image is attached as SPI flash and booted; U-Boot is stopped at `ast#`, the state in
   which `kcs_poll()` (0x27f18) keeps servicing the KCS update interface.
2. For every host write to KCS I/O port 0xCA2/0xCA3 the VM is halted at the `kcs_poll` entry (hardware
   breakpoint via QEMU's gdbstub), `IDR1` (0x1E789024) and `STR1` (0x1E78903C: IBF, CD) are set as the LPC
   bus would, the breakpoint is stepped over and one poll iteration runs. The vendor ISR (0x27bc4) consumes
   the byte; QEMU's model clears IBF on the BMC's `IDR1` read as the hardware does.
3. Messages, in the format `AlUpdate` sends them: `F8 14 | BurnAddr, EraseSize, ImageSize (big-endian), blk, count`,
   then `F8 15 | flag | payload` for the image bytes (flag = 1 on the last message of a block), then `F8 17`
   (status).
4. `control`: identical session with the first byte of the `SMCIs_FW` pattern flipped → the vendor code prints
   `[error] Cannot find a FW tag.`, nothing is written. `attack`: forged tag → `BURN COMPLETE !!`, the BMC
   resets, and the burned image is booted again for the post-reset evidence.

Outputs in the work directory: `<session>_console.log` (verbatim serial log), `attack_reboot_console.log`,
`<session>_result.json`, `summary_control_attack.json`, and the resulting `<session>/flash.bin`.
The captured logs of the run used in the report are in `evidence/`.

## Files
- `kcs_burn_poc.py` — the PoC (blocks, KCS link emulation, sessions, flash comparison)
- `bmcemu.py` — QEMU launch, serial console and a minimal GDB remote-serial-protocol client
- `static/armdis.py`, `static/xref.py` — capstone disassembler / BL-xref scanner for the U-Boot stage
- `static/mkshots_static.py` — rebuilds `image/1.png`–`3.png` from the image (via `tools/shot/shot.py`)
- `evidence/` — console logs, KCS byte trace, flash comparison, session results, screenshot specs

## Notes and limits
- This build of QEMU re-triggers a breakpoint on a plain `continue`; the PoC uses the gdb-style
  step-over (remove, single-step, re-insert). Its software breakpoints (`Z0`) hang the gdbstub, so only
  hardware breakpoints (`Z1`) are used, and memory writes are only issued while the VM is stopped.
- Not emulated: the KCS READ phase (status bytes are read from the U-Boot context), the BMC-Linux
  side of the Web/LAN update path, and real hardware timing.
