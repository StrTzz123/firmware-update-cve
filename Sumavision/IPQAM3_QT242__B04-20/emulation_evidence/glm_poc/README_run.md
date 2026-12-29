# B04-20 · PoC runs in full-system QEMU (added to the Codex record on 2026-12-29)

The Codex record (`../README_run.md`, `../qt242/`) boots the unmodified `vxWorks_romCompress.bin` to VxWorks 5.5.1
and the vendor application `IPQAM_QT242.out`, and shows TCP 21 / 1023 / 6320 listening, but deliberately sent nothing
to the update service.  The two runs below reuse that board model unchanged and send the actual PoC.

## What was run

* Server `manakaao`, `qemu-system-arm` 10.2.1 (Debian 1:10.2.1+ds-1ubuntu3.3), Python 3.11.18.
  Everything under `<report_dir>/_work/lab/` (deleted at the end of the job).
* `scripts/prep.sh` = stages `format` → `populate` of `../commands.sh` (the guest formats `/tffs0`, the package's
  `card.cfg`, a 163-byte test `boot.cfg` and the package files are written by the guest itself).  The volatile NOR
  image was identical to the Codex `populate` image (sha256 `a03978bc…`, `populate/flash.sha256`).
* `scripts/poc.sh` + `poc_vm.sh` = the `final` stage (`-M none -cpu arm926 -m 4G`, `LAB_FPGA=1 LAB_EMAC=1`,
  `NOR_RESTORE=1 NOR_SAVE=1`) with the driver `poc_arm.py` / `poc_forward.py`: hostfwd of guest 80 / 21 / 1023 /
  6320 to 127.0.0.1 on `restrict=on`, then `GET /`, FTP login, TCP 6320 (run 2 only), TCP 1023 PoC.
  QEMU start / exit and argv are in `run*/state.txt` and `run*/argv.sh`; both runs exited with code 0.

## Observed

| Probe | Run 1 (`run1/`) | Run 2 (`run2/`, independent boot) |
|---|---|---|
| `GET /` | `HTTP/1.0 302 Redirect`, `Server: Sumavision-Webs` (`probes.txt`) | same |
| FTP `USER root` / `PASS root` | `331 Password required` / `530 Login failed.` | same |
| FTP `USER target` / `PASS target` | `331` / `230 User logged in` | same |
| FTP `CWD /tffs0`, `PWD`, `TYPE I`, `PASV`, `QUIT` (after login) | no reply | no reply within 30 s |
| TCP 6320, 4 bytes `00 00 00 00` | not sent | ACKed by the guest; no reply, no console output |
| TCP 1023, token `IPQAM9.9` | `File size error!:0`, connection closed | same |
| TCP 1023, token `IPQAM3.0`, 64 bytes | `Start receive data!` → `Receive complete!` … `Updata done!` / `Now Rebooting...` | same |
| Emulated NOR at guest `0x10020000` at QEMU exit | the 64 payload bytes (`flash_after.txt`), before: `ff` | same |
| NOR model counters at exit (`board.log`) | `identify=2 prog=6062 sector erase=7` | `identify=2 prog=3128 sector erase=7` |

Codex baseline boot without PoC: `NOR identify=2 prog=6030 sector erase=0` (`../board.log`).  The 7 sector erases
are the kernel region `0x10020000..0x1021ffff`; the write loop issued 32 half-word programs (6062 − 6030).
The number of programs issued by the running system itself varies per boot (TFFS logs), which is why run 2 shows a
different total.

The QEMU translation trace of run 1 contains the handler's basic blocks at `0x2018f0f8`, `0x2018f1d4`, `0x2018f270`,
`0x2018f35c`, `0x2018f4a8`, `0x2018f54c`, `0x2018f574`, `0x2018f57c` (`in_asm`); the Codex baseline trace has none.

## Run 3 (`run3/`) — the published PoC script

Third independent boot (QEMU 2026-12-28T20:31:29Z → exit 0 at 20:34:54Z).  Same stage with `POC_SCRIPT=poc/tcp1023_poc.py`,
so the driver ran the published script instead of its built-in probe (`run3/tcp1023_script.txt`):

```
python3 127.0.0.1 47289              wrong token -> File size error!:0 ; public token -> Start receive data! ; closed without payload   (exit 0)
python3 127.0.0.1 47289 --execute    same header checks, payload -> ... Updata done! / Now Rebooting...                              (exit 0)
```

The probe-only mode leaves the service usable (the `--execute` call 1.5 s later was served); afterwards the NOR again held the
64 payload bytes at `0x10020000` (`run3/flash_before.txt`, `flash_after.txt`) with `sector erase=7`.  FTP: `530 Login failed.`
for `root`, `230 User logged in` for `target`, again no reply after the login (3 of 3 boots).

## Limits

* Not demonstrated: an FTP `STOR` (the control channel stopped answering after a successful login in all three runs;
  the emulated card has no main board, the cause was not investigated), any effect of the TCP 6320 command,
  the `IPQAM3.0_loader` variant, real hardware, and the main-board Web upgrade path.
* The model has no FPGA fabric, EEPROM or backplane; the application prints the usual start-up errors
  (`eeprom has not been initial`, PSI / card 255 timeouts).  The HTTP root redirects but `/home.asp` is 404
  (Web files belong to the main board).
* Earlier attempts of the same stage (not kept): two boots with `-m 544M` aborted in the guest's EMAC initialisation
  because the descriptor rings at `0x27f00000` are not mapped (`RAM=4G` is required, as in `board.sh`), and one run
  was stopped because of a bug in the probe logger.

`serial_excerpt.txt` files are CR-stripped excerpts of `usart0.log` (line numbers = lines of the original).
