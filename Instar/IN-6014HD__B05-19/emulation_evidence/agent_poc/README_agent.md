# Agent emulation runs (B05-19, report agent) — 2026-12-28 21:49–22:03 UTC

Later than the Codex pass recorded one level up (`README_run.md`, five unmodified boots, web server never
listening, no upload sent). These runs use the vendor binaries of `update.pkg` unchanged except for one
lab hook (see `poc/emu/make_web_labhook.py`): a scratch copy of `ipc_server` whose `HI_Media_Init@0x3a284`
returns 0, so that the vendor HTTP server starts in QEMU. Everything on the update path — HTTP server,
multipart parser, `check@0x29dc4`, `verify@0x29cfc`, worker thread `0x2962c`, installer `/mnt/mtd/ipc/upgrade`,
`allexit.sh` — is the vendor's unmodified code.

VM: `qemu-system-arm 10.2.1 -M virt,highmem=off -cpu cortex-a15 -accel tcg -m 256 -smp 1`, Debian armmp kernel
`6.1.0-50-armmp`, RAM-only initramfs (vendor `/mnt/mtd` tree from the firmware zip + Debian armel busybox
1.35 / glibc 2.36 / libssl 1.0.0), user networking `restrict=on`, one forward `127.0.0.1:<port> -> 192.168.0.158:80`.

| Run | Mode | Result |
|---|---|---|
| `web5/` | `labmode=web`, final PoC scripts, clean rebuild | 11 HTTP probes; the forged package is accepted (`upgrade succeed.`) and installed |
| `poc2/` | `labmode=poc`, final PoC scripts | `verify()` called directly: official / forged trailer accepted (exit 0), flag+1 rejected (exit 255); installer run |
| `earlier_runs/` | stdout summaries of `web1`-`web4`, `poc1` | same accept/reject results (`web1` used an earlier 3-file package; `web3`/`web4` added the `user`/`guest` probes) |

Other files: `build.out`, `harness.log`, `poc_pkg.log`, `deps.log`, `unpack.log` (clean rebuild of the final
scripts), `run_web5.out`, `run_poc2.out`, `static_verify.log` (static re-verification printout),
`SHA256SUMS` (sha256 of every file here). All VMs were shut down by the guest (`reboot: Power down`) and no
`B05-19` QEMU process was left behind.

Changes made to the raw captures: CR characters removed from the serial logs; the vendor update-server password
that `update/config` contains was replaced by a placeholder in the archived console logs (the shipped
`poc/emu/guest-init.sh` now prints it redacted). Nothing else was edited.
