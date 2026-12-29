# Addendum (CVE-report pass, 2026-12-28)

The runs recorded here stop at `goahead terminate!!!`. Cause, found afterwards in `/bin/goahead`
(0x89f90–0x89fd4): the web server starts with `popen("df | grep ubi | grep data")` and exits when no
UBI data volume is mounted (`[BOOT][ERROR] Data section attach failed.`). In this guest `/data` was an
ordinary directory, so the check never passed. Two further guest-environment gaps kept the vendor web
UI from answering: `dray_fwup` reaches an error path and calls `system("reboot")` (ends a `-no-reboot`
VM), and goahead waits for wireless interfaces named `ath0`/`ath90`.

With guest-side fixes only (tmpfs mounted with source name `ubi0:data` at `/data`, a blocking `reboot`
PATH stub, two NICs renamed `ath0`/`ath90`, a port forward for the DHCP-leased `br0` address
192.168.1.15) the same rootfs boots to a working goahead and the default-credential PoC succeeds —
see `../README.md` (Emulation Verification) and `../poc/emu/`. The records in this directory are kept
unchanged as the first-pass evidence.
