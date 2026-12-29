Level-2 (qemu-user) records of this report, captured 2026-12-29 11:55-12:10 CST with poc/emu/run_l2_ubootupg.sh.
caseA: no credentials, hijack_process=3 -> 401 (negative control).  caseC: loopback client (vendor AUTH_OK rule), hijack_process=3 -> handler ran.
caseW: no credentials, hijack_process=1 (setup-wizard state) -> handler ran.  *_xh_exec.log: commands the firmware ran through the stand-in busybox/mtd.
*_qemu_strace_extract.log: execve/openat/clone lines of 'qemu-aarch64 -L / -strace /usr/sbin/net-cgi' (full traces were 0.1-6 MB and are not kept).
