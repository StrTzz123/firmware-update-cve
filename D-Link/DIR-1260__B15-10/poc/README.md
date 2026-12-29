# PoC — D-Link DIR-1260 4.5.2 (B15-10)

* `forge_firmware.py` — reproduces the device-side integrity check of `libglobal.so:d_firmware_open`
  (`MD5("feb007bdabac4b40bff2b216aa23e597" || image[:-0x14])` + `00C0FFEE`) and stamps a modified image so that
  the vendor check reports `Signature OK!`. `verify` re-computes the trailer of the original image, `forge`
  re-stamps a modified image, `control` keeps the original trailer (-> `Wrong signature!` on the device).
  `--squashfs new.sqfs` replaces the rootfs inside the image (mksquashfs output) before stamping.
* `mipsdis.py` — annotated capstone disassembler (MIPS32 LE) used to locate the code: `mipsdis.py <elf> <start> <end>`.
* `emu/` — full-system QEMU PoC (see README_run in `../emulation_evidence/glm_fullsystem_poc/`):
  * `run_vm.sh <work> <firmware.bin> <forged.bin> [control.bin]` builds the initramfs (`build_initrd.py`) from the
    vendor SquashFS (`unsquashfs -o 3407872`), Debian `linux-image-4.19.0-21-4kc-malta` modules and
    `busybox-static` (mipsel), then boots the router inside a loopback-only network namespace.
  * `vmd.py` — driver: starts the fake update server, boots QEMU, runs guest command blocks from `<work>/run/cmds/*.cmd`
    over the second UART and logs everything to `<work>/run/`. Create `<work>/run/STOP` to end the VM.
  * `fake_server.py` — imitates `http://fwupdate.dlink.ru` (DNS + HTTP; forged `dislocation`/`exclude`/`latest`/`.des`
    answers and the forged image).
  * `lab/init`, `lab/setup.sh` — PID-1 stub that only prepares the QEMU hardware and then `exec`s the unmodified
    vendor `/sbin/init`; the command server on ttyS1.

Use the vendor CLI non-interactively: `dmsc -s <script>` (one command per line, e.g. `get Device.Services.Autoupdate.`).
