# PoC and verification scripts — B09-13 (Barix Exstreamer Streaming Client 3.22)

All scripts read the Update Kit only; nothing talks to a device. Run them from the report directory.
`<kit>` is the unzipped `streaming_client_kit_v322_20220308.zip`
(SHA-256 `ce42f1eae05355104f98164549d7af2b63a475d6b5c22fcf7eeead9999ea5592`).
`verify_static.py` needs `capstone` and `emu_gate.py` needs `unicorn` (both in `~/.conda/envs/iotverify`).

| File | Purpose |
|---|---|
| `verify_static.py` | Read-only re-verification of every static claim: module headers, checksum recomputation, disassembly of the routine and its call sites, strings with file offsets, crypto keyword scan, kit text with line numbers. Output: `verify_static.log` |
| `forge_image.py` | Patches payload bytes of a module image and stores the checksum the vendor routine expects |
| `emu_gate.py` | Runs the unmodified gate code of `UNIFULL.SPB` and `rupdate.rom` under Unicorn on vendor, corrupted and forged images. Output: `emu_gate_transcript.txt` |

## Reproduce

```sh
unzip -q streaming_client_kit_v322_20220308.zip -d <kit-dir>      # creates <kit-dir>/streaming_client_kit_v322_20220308
KIT=<kit-dir>/streaming_client_kit_v322_20220308
PY=~/.conda/envs/iotverify/bin/python

$PY -I poc/verify_static.py $KIT poc/verify_static.log            # 372 lines
python3 -I poc/forge_image.py $KIT/update_rescue/stream.rom 2a EBFE stream_forged.rom
$PY -I poc/emu_gate.py $KIT poc/emu_gate_transcript.txt
```

`forge_image.py` prints (`forge_transcript.txt`):

```
patched    +0x2a: fa 33 -> eb fe
checksum   +0xe: 0xece1 -> 0x21f0
forged     stream_forged.rom sha256 10d0420e31ce73350df4f64664098da7f4a74559637edf5f835db247bd9fb595
```

`emu_gate.py` result for that image (`emu_gate_transcript.txt`):

```
A  call 0xae03                  -> AX=0x0000
B  POST handler 0x2708          -> error code 0
C  POST handler 0x2917          -> reached 0x4d9b (flash routine): ACCEPTED
D  TFTP path 0x6f14             -> reached 0x4d9b (flash routine): ACCEPTED
```

With the checksum word left untouched the same patch gives `AX=0xcaf1`, handler error 8 and a TFTP reset.

## What the emulation models

`emu_gate.py` patches no vendor instruction. It maps the module at CS=1000h (IP = file offset), reproduces the
bootloader data segment (module bytes from file offset 0xAB86, the base that resolves the format-string offsets
used by the code), places the image under test at segment 4000h, stores that segment in `[0x6D74]` as the
download code does, and hooks only the callees `0x4D9B` (flash routine), `0xAC95` (TFTP error sender),
`0x76A8` (delay) and `0x33D` (reset) to record where control goes. The POST handler fragment starts at `0x2708`,
after the first block has been copied into the RAM staging segment; its stack frame is prepared by the script.

## Full-system replay

The earlier emulation pass is documented in `../emulation_evidence/README_run.md`. Its scripts were re-run
unchanged (`../emulation_evidence/agent_replay_20261229T003628Z/commands.sh`, copies of the harness with only
the lab path and the GDB socket path adapted); the transcript is
`../emulation_evidence/agent_replay_20261229T003628Z/fullsystem_transcript.txt`.
The harness needs the scripts `qemu_run.py`, `board.py`, `network.py`, `manifest.py`, `decode_tb.py`,
`collect.py`, `check_qemu.sh`, `env.sh`, `sample.sha256` and `sample.fw` next to `commands.sh` in `<lab>/out/`,
plus `emu_boot_probe.py` in `<lab>/`.

## Not covered

The upload to the bootloader's own HTTP server and the updater's HTTP transaction were not executed (no model of
the bootloader's update-mode network stack, no update server in the sandbox); these steps in the report's Proof
of Concept rest on static evidence and the vendor's documentation.
