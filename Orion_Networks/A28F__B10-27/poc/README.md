# B10-27 — Orion Networks A28F, PoC and verification scripts

Everything here only *reads* the firmware; nothing of the firmware is executed natively or written
outside a scratch directory. Python needs the standard library plus `unicorn`/`capstone` as found in
`~/.conda/envs/iotverify` (run with `-I`; paths are passed as arguments).

| file | purpose |
|---|---|
| `unpack.py <zip> <work>` | zip members → `<work>/package`, zlib-expanded `Bootstrap.bin` / `NOS.bin` / `rom.bin` → `<work>/images`; verifies the additive checksum of both members |
| `forge_image.py <work>/package <work>/forged` | patches the VxWorks target-name string, re-deflates, rebuilds the 32-byte header; writes `forged_unsigned.img` (what the bootstrap accepts), `forged_signed.img` (what `extOamFileCrcCheck` accepts), `forged_nofix.img` (stale checksum, negative control) |
| `emu/emu_gates.py <work> [all\|boot\|nos]` | runs the vendor bootstrap loader `0x8350B790` and the NOS `extOamFileCrcCheck` `0x8049EA10` under Unicorn (MIPS32 BE) on genuine / corrupted / forged images; exit 2 = harness error |
| `emu/run.sh <zip> <scratch>` | the three steps above in one go (≈ 45 s); refuses an existing scratch directory |
| `emu/logs/emu_gates.log` | captured output of the final run (10 cases) |
| `analyze/mipsdis.py` | capstone disassembler helper (`strings`, `dis`, `xref`, `bytes`) for the two images |
| `analyze/find_sum_loops.py <work>/images` | lists the image-magic sites and the call sites of the check routines |
| `make_shots.py <report_dir> <work>` | renders `image/*.png` with `tools/shot/shot.py` from the images and the log |

```
bash poc/emu/run.sh ~/FirmwareUpdateAudit/downloads/batch_10/orion/NOS_4.15.1584.A28F-WEB.002.20190227.zip /tmp/b10-27
~/.conda/envs/iotverify/bin/python -I poc/make_shots.py . /tmp/b10-27
rm -rf /tmp/b10-27
```

What the emulation models (see the docstring of `emu_gates.py`): the vendor bytes are mapped unmodified;
`printf` (0x8358F8F4), `read` (0x83591148), `errno` (0x8358E0A8), the RAM-bounds callback pointer at
0x835D521C (RAM_LOW 0x80100000 / RAM_HIGH 0x82000000 assumed) and the NOS `log()` (0x808FB6D0,
0x802A5740) are replaced by `jr $ra` in emulated RAM and implemented in Python. Execution stops at the
entry of the zlib decompressor (0x835A29D0) — i.e. after the gate — or when the loader returns.
`lstFirst`/`lstNext` (0x803547B4 / 0x80354804) of the NOS run unmodified.
