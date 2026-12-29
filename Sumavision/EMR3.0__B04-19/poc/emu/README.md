# Emulation of the TCP:22 update service (CVE report B04-19)

Scripts behind the "Emulation Verification" section of `../README.md`. They drive the vendor
`TaskUpdata` code of `VxWorks_V3039/vxWorks` (EMR3.0 V3.0.3.9) under `qemu-arm` user mode.

| File | Purpose |
|---|---|
| `vxstub.c`, `vxstub.elf` | Shim that maps the unmodified vendor ELF at its link addresses and calls `TaskUpdata` (0x20193258). The VxWorks kernel, socket and NOR flash services are replaced by the shim; the vendor code of `TaskUpdata` and of `sscanf`, `sprintf`, `strlen`, `strcpy`, `bzero` runs unchanged. Build command: comment at the top of `vxstub.c` (clang + lld). |
| `run_emu.sh NAME MAXCONN -- CLIENT...` | Starts the shim under `qemu-arm` inside a private network namespace (`unshare -Urn`: TCP port 22 can be bound without privileges and no packet leaves the host) and runs the client in the same namespace. Logs go to `_work/emu/out/`. |
| `emu_client.py` | Client: `update` (header and bytes only, no credential), `bad` (malformed or oversized headers), `verify` (flash dump against the payload). |
| `trace_symbols.py` | Maps the `qemu-arm -d in_asm` log of a run onto the symbols of the vendor image and compares every executed instruction word with the file. |
| `evidence_2026-12-28.tar.gz` | Raw logs of the runs quoted in the report; `manifest.txt` inside lists the commands and hashes. |

To reproduce, unpack `EMR3.0_V3.0.3.9.zip` (SHA-256 in the report) so that
`_work/emu/extracted/EMR3.0_V3.0.3.9/VxWorks_V3039/vxWorks` exists relative to the report
directory, then run the commands listed under "Emulation Verification". `_work/` is scratch
and should be deleted afterwards.

Warning: `emu_client.py update` is written for this emulation only. Against a real EMR3.0 it
erases a NOR flash region and reboots the device.
