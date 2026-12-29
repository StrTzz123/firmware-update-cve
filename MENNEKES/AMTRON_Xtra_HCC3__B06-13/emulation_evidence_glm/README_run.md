# B06-13 — additional emulation evidence (CVE report job, 2026-12-29)

The earlier Codex pass (`../emulation_evidence/`, unchanged) booted the vendor image and fetched `GET /`.
This directory holds the runs that exercise the firmware-update API. Same machine (`manakaao`), same
QEMU 10.2.1, same boot flow (`qemu-system-arm -M netduinoplus2 -cpu cortex-m4 -accel tcg`, `-plugin
board*.so,mode=final`), firmware bytes unmodified.

| Directory | What was run | Result |
|---|---|---|
| `probe1_api_403/` | MHCP GETs with `Pin=0000` / no Pin | all `HTTP/1.1 403 Forbidden` |
| `dbg6_pin_check/` | HW breakpoint at `0x0804484A` (gdbstub, read only), dump of the three strings the request PIN is compared with | `"12345678"`, `"999999"`, `"1111"`; `Pin=12345678` -> `200 OK` |
| `poc6_full/` | `emu_run.py poc6 poc_full` (`B0613_WLAN_STATE=0x14 FINISH=1`): QSInfo with wrong/no/default PIN, InitSWUpdate, 3081 x SendSWBlock (tampered image, CRC recomputed), ValidateSWUpdate, `pmemsave`, FinishSWUpdate | tampered image `{"SWStatus":"OK"}`, console `Successfully verified firmware image. Set flag and restart.` / `PERFORMING SOFTWARE RESET!` |
| `poc7_badcrc/` | same with `FIXCRC=0 FINISH=0` (negative control) | `ValidateSWUpdate` -> `{"SWStatus":"Not validated"}` |
| `poc8_client/` | fresh boot, standalone `poc/mhcp_update_poc.py` | identical outcome (output in `poc_client_output.txt`) |
| `repro/` | `bash poc/emu/repro.sh <image> repro 1 1` from an empty `_work/` (final check of the documented reproduction path) | same outcome as `poc6` (tampered image `acee4621…` -> `OK` / `OK`, `PERFORMING SOFTWARE RESET!`) |
| `4_emulation.txt`, `5_emulation.txt` | text rendered into `image/4_emulation.png`, `image/5_emulation.png` | |

Files per run: `command.txt` (QEMU command line), `result.json` (machine-readable summary incl. hashes),
`console.txt` (UART5, CR -> LF), `poc/transcript.txt` (every logged HTTP request/response, bodies of
`SendSWBlock` shortened), `poc/*.req.txt` / `poc/*.resp.raw` (exact bytes), `nor_trace.txt` (`[nor]`
lines of the lab NOR model: 16 erases, 3081 write-buffer programs).

## Lab model (differs from hardware — disclosed)
1. `board2.c` = Codex `board.c` + AMD/Fujitsu command-set model over the external NOR window
   `0x60000000-0x63FFFFFF` (unlock `0xAA/@0xAAA`, `0x55/@0x554`; write-to-buffer `0x25`, count, data,
   `0x29`; erase `0x80`,`0x30` -> 128 KiB; status read `0x70`). Without it `InitSWUpdate` hangs in the
   erase poll. Programming is immediate and bit-AND only.
2. `B0613_WLAN_STATE=0x14`: the `SendSWBlock` handler first waits for the WGM110 WLAN module state
   (`0x08039A48`, `0x08039A94`); the module is not modelled, so the state byte `0x200005A4` is forced
   to `0x14` once per millisecond. This is the only guest-state write performed by the lab.
3. No vendor bootloader: the reset area is built from the vector table embedded at file offset
   `0x180C00`; external RAM/OTP/flash start blank, so the firmware uses its built-in default
   configuration ("Using default ...Config"), which is why the default PINs are valid here.
4. QMP was used for `pmemsave` dumps and the gdbstub only for reads (registers, memory).

After `FinishSWUpdate` the firmware performs its software reset; with `-no-reboot` QEMU stays in the
reset state and is terminated by the supervisor. All QEMU processes of this job were reaped.
