# PoC — MENNEKES AMTRON Xtra (HCC3 V1.13), unsigned firmware update (B06-13)

## `mhcp_update_poc.py` — client only
Sends the request sequence of the vendor "Firmware Update" page (MHCP API, TCP 25000) with a tampered
copy of the vendor image: one byte of the embedded page is changed and the CRC32 in header word 0 is
recomputed. Wrong `Pin` -> `HTTP/1.1 403 Forbidden`; with a valid PIN the device answers
`{"SWStatus":"OK"}` to `ValidateSWUpdate` and `FinishSWUpdate`.

```sh
python3 poc/mhcp_update_poc.py --host 127.0.0.1 --port <port> --pin 12345678 \
       --firmware AMTRON_HCC3_1_13_10141.bin [--keep-crc] [--no-finish]
```

* `--keep-crc`: negative control (tampering with the stale vendor CRC -> `"Not validated"`).
* PIN candidates compiled into the firmware: `12345678`, `999999`, `1111` (accepted by the emulated
  device with empty configuration storage; `222222`, `33333333`, `000000000000` are further defaults).
* For lab devices / emulators only.

## `emu/` — full-system QEMU reproduction
`emu_run.py` boots the vendor image in `qemu-system-arm -M netduinoplus2 -cpu cortex-m4` with the lab
board model `board2.c` and runs a PoC stage (`poc/poc_full.py`). `repro.sh` does everything:

```sh
bash poc/emu/repro.sh /path/to/AMTRON_HCC3_1_13_10141.bin poc6 1 1     # tamper + CRC fixed + finish
bash poc/emu/repro.sh /path/to/AMTRON_HCC3_1_13_10141.bin poc7 0 0     # negative control (stale CRC)
```

Files: `board2.c` (board model; `emulation_evidence/board.c` plus a NOR flash command-set model and
the WLAN state hook `B0613_WLAN_STATE`), `carve.py` (image split), `emu_run.py` (single-VM supervisor),
`poc/common.py` (raw HTTP client + transcript), `poc/poc_full.py` (PoC flow), `poc/rsp.py` +
`poc/dbg6.py` (gdbstub read of the three PIN strings), `armdis.py` (capstone listing),
`make_shots.py` (renders `image/*.png` from firmware bytes and `emulation_evidence_glm/`).

Evidence of the runs used in the report: `../emulation_evidence_glm/`.
