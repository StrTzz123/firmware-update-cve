# PoC evidence added by the CVE report job (2026-12-29, server time)

## poc_l2/  - Level 2 (qemu-user), produced by `poc/l2_param_cgi.sh`
- `transcript.txt`: full output of the last run (05:34 CST). Unmodified vendor `param.cgi`
  (sha256 50674c401485a7ed3f670d456fff7f215f9224ea70d9b6499d95c070bcf53975) and vendor busybox
  run under qemu-arm 10.2.1 inside a bwrap jail; `/usr/bin/md5sum` is the host binary (popen).
- `1_bad.out`, `2_ok.out`: raw CGI responses; `V60SS_F63.HI_V9.1.44_poc.img`, `md5.txt`: the
  attacker-built package and its self-computed Content-MD5.

## poc_fullsystem/  - Level 1 (full-system QEMU), produced by `poc/emu_poc.py` (05:27 CST)
- `transcript.txt`, `console.log`, `qemu.cmd`: vendor userland booted (lighttpd + upgrade daemon),
  factory-default `/data/passwd.conf`, 401 Digest challenge, and the Digest admin/admin attempts
  that were all rejected. Lab-only steps are labelled "LAB STEP" in the transcript (lighttpd was
  restarted with a config copy that sets `server.errorlog`; the restarts partly failed with
  "Address already in use"). No upload was sent in this run.
- The same directory contents of the boot-only Codex run (00:37-00:47 CST) are the other files
  of this folder (`README_run.md`, `netstat.txt`, `verification.txt`, `web/`, `full/`, `cold/`).
