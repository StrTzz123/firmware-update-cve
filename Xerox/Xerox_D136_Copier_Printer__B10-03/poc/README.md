# PoC — B10-03, Xerox D136 Copier/Printer (software 35.02.21)

Everything here is host-side analysis of the firmware file. No device is contacted and no vendor code runs
natively: the vendor instructions are only interpreted by Unicorn (PPC32 big-endian).

## One command

```sh
# from the report dir; needs python3 (standard library) and the conda env iotverify (unicorn, capstone)
bash poc/repro.sh /path/to/Xerox_D136_CopierPrinterSW_35_02_21.zip _work/repro
```

About 8 seconds. The script unpacks the zip, rebuilds every evidence file and compares it byte for byte with
the copies in this directory; it exits non-zero (3/4) if a comparison fails. Expected final lines:

```
transcript of the shipped package == poc/evidence_emulation.txt
transcript of the forged package == poc/evidence_forged.txt (lines 8-end)
```

## Files

| File | Purpose |
|---|---|
| `unpack.py` | zip -> `D136CP_XC_350221_171006.bin`, MiniOS ROM images, `vx-small.raw` (= `downLoad.bin`), `vx-main.raw` |
| `verify_static.py` | offsets of the update-chain and crypto strings in the three code images |
| `gate_context.py` | capstone listing of the MiniOS boot gate, the NVRAM lookup and all call sites of the checksum routine |
| `forge_package.py` | builds `forged.bin`: marker string in `downLoad.bin`, re-deflated, Size and CheckSum rewritten |
| `emu_minios_dlid.py` | Unicorn run of the vendor boot gate (stage 1) and of `downLdrSumCheckForOuter` (stage 2), with negative controls |
| `make_shots.py` | renders `image/1.png` … `image/5_emulation.png` from the firmware bytes and the transcript |
| `repro.sh` | the sequence above |
| `evidence_*.txt` | verbatim outputs of this pass (clean extraction) |

## Direct use

```sh
python3 -I poc/unpack.py Xerox_D136_CopierPrinterSW_35_02_21.zip _work/u
python3 -I poc/forge_package.py _work/u/D136CP_XC_350221_171006.bin _work/forged.bin
~/.conda/envs/iotverify/bin/python -I poc/emu_minios_dlid.py _work/u/D136CP_XC_350221_171006.bin
~/.conda/envs/iotverify/bin/python -I poc/emu_minios_dlid.py _work/forged.bin
# screenshots (needs the report dir as third argument):
~/.conda/envs/iotverify/bin/python -I poc/make_shots.py _work/u/D136CP_XC_350221_171006.bin poc/evidence_emulation.txt .
```

## Reading the emulation output

- `serial|` lines are what the vendor code passes to its print routine (stubbed, not a real UART).
- `stub | inflate(...)` replaces the ROM's inflate wrapper with host zlib in strict mode, so Adler-32 is checked.
- `stop | blrl @0xfff056a0: control transferred to r31 = 0x00010000` is the verdict: the vendor code was about
  to start the image it inflated at 0x00010000 (execution stops before the jump).
- `EMU_TRACE=1` in the environment adds an instruction trace of the gate and of the checksum loop.
