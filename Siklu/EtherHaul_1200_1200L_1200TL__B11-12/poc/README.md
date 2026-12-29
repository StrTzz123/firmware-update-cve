# PoC / reproduction material — B11-12 (Siklu EtherHaul 1200/1200L/1200TL 3.7.1.17201)

Finding: the setuid-root management CLI `home/sw/bin/cli.bin` has a hidden command `debug login`
whose only authentication is `strcmp(str2md5(password), "d75289f6bd0c25ed270541d5657486fd")`; on success it
runs `setuid(0)`, `setgid(0)` and `execle("/bin/sh", ...)`. See `../README.md`.

The plaintext of the hard-coded digest is **not known** — the dynamic proof therefore forces the final branch.
Everything was run on the analysis server inside a scratch copy; the firmware file itself was only read.

## Files
| File | Purpose |
|---|---|
| `unpack.py` | ZIP → uImage check (CRC32s) → carve squashfs (offset 0x20000, 12,388,350 B) → `unsquashfs` (needs `~/.conda/envs/iotverify/bin` in PATH) |
| `dis_mips64.py` | capstone disassembler for these ELF64 BE MIPS64 binaries: resolves GP-relative GOT loads to symbols and `.rodata` strings (`dis.py <elf> <start_hex> <end_hex> [--gp 0x12010fda0]`) |
| `md5_dict_check.py` | bounded targeted dictionary check of the hard-coded MD5 (95,172 candidates, no hit) |
| `emu/tp_shim.py` | scratch-copy patch of `lib64/ld-2.4.so` that makes this glibc-2.4 userland run under qemu-user (thread pointer in `$26`, see docstring) |
| `emu/k0_scan.py` | counts the instruction forms that read the thread-pointer register `$26` in the image |
| `emu/debug_login_emu.py` | runs the vendor `debug login` flow under qemu-mips64 (pty + bwrap), variants `reject` / `force` |
| `emu/evidence/*.txt` | real captured output of the runs shown in the screenshots |

## Reproduce
```sh
export PATH=$HOME/.conda/envs/iotverify/bin:$PATH
W=<scratch dir>
python3 unpack.py EH-1200_1200L_1200TL.ZIP $W            # -> $W/rootfs
unsquashfs -ll $W/squashfs.bin | grep cli.bin            # -rwsr-xr-x root/root ... cli.bin  (setuid root)
python3 dis_mips64.py $W/rootfs/home/sw/bin/cli.bin 0x120003040 0x120003234   # AthenticateRootUser
python3 dis_mips64.py $W/rootfs/home/sw/bin/cli.bin 0x120003548 0x1200035a8   # PerformEnter: strcmp(line, "debug login")
chmod u+w $W/rootfs/lib64/ld-2.4.so && python3 emu/tp_shim.py $W/rootfs/lib64/ld-2.4.so   # (file is 0555 in the image)
python3 emu/debug_login_emu.py $W/rootfs reject $W/out   # wrong password -> no shell
python3 emu/debug_login_emu.py $W/rootfs force  $W/out   # forced branch -> fork/setuid/setgid/execve("/bin/sh")
qemu-mips64 -cpu Octeon68XX -L $W/rootfs $W/rootfs/usr/bin/mkimage -l <siklu-uimage-3.7.1-17201>
```

Notes
- `tp_shim.py` needs write permission on the scratch copy of `ld-2.4.so` (mode 0555 in the image).
- `debug_login_emu.py` creates a temporary `cli.bin.emu` next to `cli.bin` in the scratch tree and removes it again.
- Requires `qemu-mips64`, `bwrap`, `llvm-objdump` (used to echo the trampoline), Python 3, pygments + node for `tools/shot/shot.py`.
- Never run this against a real device or a network you do not own.
