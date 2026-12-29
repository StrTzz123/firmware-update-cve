# PoC — hard-coded RSA key in `luci.model.tmp_decrypt` (B16-30, TP-Link Deco X50 v1.3.0 Build 20240227)

Everything here runs the firmware's own binaries (`usr/bin/openssl` 1.0.2d, `usr/bin/lua` 5.1.5, `nixio.so`,
the byte-compiled LuCI module) under QEMU; the firmware image itself is never modified.

| File | Purpose |
|---|---|
| `lua51_disasm.py` | lister for the stripped Lua 5.1 bytecode used by this firmware (lnum integer constants): constants with file offsets + instructions; `--strings` prints only string constants, `--only NAME` one function |
| `extract_key.py` | attacker step 1: concatenate PEM constants K12..K38 of `tmp_decrypt.lua` into a key file and cross-check every line against the raw file |
| `poc_l2_usermode.sh`, `poc_drv.lua` | user-mode PoC (`qemu-aarch64 -L <rootfs>`): extract → validate → encrypt like the app → offline decrypt → call the firmware's `tmp_handle_string()` |
| `emu/build_vm.sh`, `emu/init`, `emu/observe`, `emu/poc.lua`, `emu/run_vm.py`, `emu/mkinit.py`, `emu/prepare.py` | full-system PoC: vendor rootfs as initramfs with an Alpine `virt` kernel, PoC run inside the guest (recipe from `../emulation_evidence/`) |
| `emu/usermode_run/`, `emu/fullsystem_run/` | raw outputs of the runs quoted in the README |
| `shots/` | the `tools/shot/shot.py` specs of `image/*.png` (the exact text of each screenshot) |

Get the rootfs (read-only): `7z x` the vendor ZIP → `.bin`; `dd bs=6164 skip=1` gives the UBI image;
`ubireader_extract_images` → `*rootfs.ubifs` (SquashFS 4.0/xz) → `unsquashfs -d rootfs`.

```sh
bash poc_l2_usermode.sh <rootfs> <out>            # qemu-user level
CT=$(cat <out>/ct.b64)
bash emu/build_vm.sh <work> <rootfs> "$CT"        # <work>/rootfs must be (a link to) <rootfs>
python3 -I emu/run_vm.py <work> <work>/out 280    # one VM, loopback-only forwards, stops itself
```

Note: without `binfmt_misc` the `/bin/sh` + `openssl` child forked by the module in the qemu-user run is
executed by the host; the full-system run uses firmware binaries for the whole chain.
