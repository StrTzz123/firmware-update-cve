# Emulation evidence — B14-01 Htek UC926S (DSPG dvf99 rootfs, armel)

## What was run

- Full-system QEMU through the IotAgentQemu `MicroVmSubstrate` (`arch=armel`, `bus_mode=cfm`, 512 MB, guest
  192.168.0.1, host port forward to guest port 80), kernel `~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp`,
  work dir `/tmp/b1401emu` → `<report_dir>/_work/emu` (short path for the QEMU unix sockets).
- Guest setup (`scripts/run.sh`): bind-mount a stub over `/css/cssload.sh`, tmpfs on `/hlfs`, start
  `/usr/bin/voip` with `LD_PRELOAD=/ro_verifier/segv.so`. The shim (`scripts/segv.c`, freestanding ARM, no libc)
  forks a ptrace tracer that seizes the process and all its threads and prints the registers and the last
  syscalls of any thread receiving SIGSEGV/SIGBUS/SIGILL/SIGABRT/SIGFPE. Build command: `commands.sh`.
- Three runs:
  1. **Crash dump** (`boot_run1.txt`, tracer without parking). `voip` runs its file-manager initialisation,
     the main thread clones thread 178, which calls `access("/dev/voice0")` (ENOENT) and then jumps to a NULL
     function pointer (`pc=0x00000000`, `lr=0`, `sp=0`, fault address `0x6c`). `voip` exits with status 139.
  2. **Parking** (`boot_run2.txt`). The tracer parks the NULL-call thread on a private stack instead of letting
     it die. The main thread stays blocked; after 60 s `netstat -ltn` is empty and the nine unauthenticated
     probes time out. `ev6_emulation.txt` is the transcript rendered in `image/5_emulation.png`.
  3. **Placeholder `/dev/voice0`** (raw log not kept: the log dump step did not finish). After 60 s there was
     still no listening socket.
- `scripts/run.sh` is the run-3 variant (it contains the `/dev/voice0` lines). Runs 1 and 2 used the same script
  without those lines; run 1 used the non-parking build of `segv.c`.

## Results

- Boot: OK (about 12 s). Vendor daemon: starts, does not reach its embedded HTTP server.
- Endpoints: not reachable, so their dynamic behaviour is **not verified**.

## Limits and unverified items

- The DSPG dvf99 baseband (`8000000.css` platform device) and the voice device (`/dev/voice0`) do not exist in
  the generic ARM `virt` machine, and the initialisation thread that depends on them cannot be satisfied.
- `qemu-arm` user mode works on the host (`busybox echo hi` succeeds) but was not used for `voip`.
- The raw output of run 3 and the complete guest-side `voip` logs of runs 1 and 2 were not preserved; the
  scratch directory `_work/` was deleted after the evidence had been copied here.

## Files

| File | Content |
|---|---|
| `ev6_emulation.txt` | transcript rendered in `image/5_emulation.png` (lines 1–73 of the run-1/run-2 output) |
| `boot_run1.txt`, `boot_run2.txt` | raw driver output of runs 1 and 2 |
| `scripts/vm_run.py` | driver: boot, run the guest script, send raw HTTP probes, dump everything |
| `scripts/run.sh`, `scripts/post.sh`, `scripts/probes.json` | guest setup, log dump, the nine probes |
| `scripts/segv.c`, `scripts/cssload.sh` | ptrace tracer shim, baseband-loader stub |
| `scripts/mkshots.py` | builds `ev6_emulation.txt` and renders the five screenshots with `tools/shot/shot.py` |
| `commands.sh` | commands actually executed |
