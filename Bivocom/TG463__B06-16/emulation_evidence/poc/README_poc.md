# B06-16 · Bivocom TG463 — PoC runs (report-writing pass)

The files one level up (`../README_run.md`, `boot.json`, `probes.txt`, ...) are the earlier boot-only
pass: the vendor user space started and the LuCI login page was reachable, but nothing was logged in
or submitted. This `poc/` folder holds the runs made while writing the CVE report, with the scripts
kept in `../../poc/`.

| Run | Directory | Result |
|---|---|---|
| L1 full system, **pristine** vendor rootfs, shipped credential `admin`/`admin` | `run_l1_fullsystem/` | login accepted; injected `ftp_path` command ran as `uid=0(admin) gid=0(root)`; vendor `platform_check_image` returned 0 on a forged image |
| L1 full system, same PoC with a lab password hash (supplementary) | `run_l1_fullsystem_labhash/` | identical result |
| L2 qemu-user, vendor `verify_image` | `run_l2_qemu_user/` | forged image accepted when its name contains `MT7621`/`MT7628` (exit 0), rejected otherwise (exit 1) |

* `vm.log` — host driver log: QEMU argv, boot wait, every request with status and body size, SIGTERM,
  "qemu-system processes left for this run: 0".
* `poc_http.txt` — raw HTTP exchange of every step (request line, headers, body; response status,
  headers, body). Session ids and `;stok=` tokens in it belong to the destroyed VM.
* `observer.log` / `console.log` — guest ttyS1 observer snapshots (processes, listeners, marker
  files) and kernel/console output of the vendor init.
* `result.json` — machine-readable summary (statuses, marker bodies, kernel/initramfs sha256).
* `l1_transcript.txt` — condensation of `vm.log` + `poc_http.txt` + `observer.log` as rendered in
  `image/4_emulation.png` (long lines wrapped, session id/token masked, indentation added; every
  other character comes from the raw captures).
* `pack_pristine.log` — initramfs build log ("no hook: etc/shadow is the pristine vendor file").

QEMU: 10.2.1, `qemu-system-mipsel -M malta -cpu 24Kf -m 256 -accel tcg`, kernel
`~/datasets/kernels/vmlinux-4.19.0-21-4kc-malta` (sha256 `0fdd38f2…351b`), initramfs sha256
`2468df100e1878ee39d60eaf7172546f4c411449f479336fb5325f728b2a018b` (pristine). One VM at a time;
each run ends with SIGTERM and a check that no VM of this run is left.

Two earlier boots of the same session were aborted by bugs in the host driver (not by the firmware)
and are not kept.
