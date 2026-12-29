# B15-26 — Htek UC920U fw920U 2.42.6.7.123: PoC and verification scripts

Reproduce from the report directory (vendor ZIP is only read; everything else is written under
`_work/`, which is deleted afterwards):

```sh
python3 -I poc/emu/extract.py /home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_15/htek/fw920U_2.42.6.7.123_20260306.zip _work
~/.conda/envs/iotverify/bin/ubireader_extract_files -o _work/rootfs _work/root.ubifs
bash poc/build_poc.sh _work                                   # tampered.rom, tampered_sumfix.rom, forged.rom
python3 -I poc/emu/make_harness.py _work/rootfs _work/l2      # voip_harness (entry-patch copy of usr/bin/voip)
poc/emu/run_matrix.sh _work/rootfs _work/l2/voip_harness _work/fw/920U/fw920U.rom _work/poc
poc/emu/run_backdoor.sh _work/rootfs _work/poc/overlay_wpa_supplicant
```

The size and SHA-256 of `forged.rom` differ slightly from build to build because 7z stores a timestamp.

| File | Purpose |
|---|---|
| `backdoor_bindshell.c` | freestanding ARMv7 bind shell (TCP/1337 → `/bin/sh`), built as the replacement for `overlay/wpa_supplicant` |
| `build_poc.sh` | builds the payload, rebuilds `RES_COM.zip` with the replaced overlay binary and produces the three test containers |
| `emu/extract.py` | ZIP → `fw920U.rom`, member files, `root.ubifs`; prints the header values |
| `emu/romtool.py` | container format: `inspect`, `flip`, `rechecksum`, `forge` (length word, 16-bit sum, MD5) |
| `emu/make_harness.py` | copies `usr/bin/voip` and redirects its entry point to a stub that calls `UpgradeImpl_CheckRomFile` (voip+0x18de64); log sink → `write(2)` |
| `emu/run_gate.sh` | runs the gate under `qemu-arm` on one container (bwrap, read-only root, ROM on a tmpfs); exit 0 = accepted |
| `emu/run_matrix.sh` | runs the four containers and prints the transcript |
| `emu/run_backdoor.sh` | runs the PoC overlay binary under `qemu-arm` in a private network namespace |
| `emu/disasm.py`, `emu/xref.py`, `emu/plt.py` | capstone disassembly helper, BL/literal cross references, PLT and string lookup |
| `emu/make_shots.py`, `emu/write_meta.py` | render `image/*.png` from `emu/evidence/`, write `meta.json` |
| `emu/evidence/` | saved outputs: `gate_disasm.txt`, `l2_transcript.txt`, `l2_backdoor.txt`, `l2_cephfs_stat.txt`, `harness_diff.txt`, `harness_stub.txt`, `build_poc.log`, `res_overlay.txt`, `extract.log` |
