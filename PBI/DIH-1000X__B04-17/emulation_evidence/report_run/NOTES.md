# B04-17 · report pass — PoC run records (2026-12-29 04:03–04:10 CST)

This directory was produced by the CVE-report pass on top of the Codex environment record
(`../README_run.md`, `../commands.sh`, which only did anonymous GETs). Guest environment, kernel,
user-space packages and the vendor tree are those of the Codex recipe; the vendor Java classes,
JSPs, scripts and binaries were not modified. The scripts are archived in `../../poc/`.

## What was run

`bash poc/reproduce.sh <firmware> <workdir> <outdir>` (= `poc/unpack_upg.py` → `poc/mk_poc_upg.py` →
`poc/emu/build.sh` → `poc/emu/run_poc.py` + `poc/poc.py`), always on this server:

```
qemu-system-x86_64 -name DIH-1000X__B04-17-6000V -machine pc -accel kvm -cpu host -m 3072 -smp 2
  -nodefaults -no-reboot -display none -monitor none -serial stdio
  -kernel vmlinuz-5.15.0-1004-kvm -initrd guest.cpio
  -append 'console=ttyS0,115200 earlyprintk=serial,ttyS0,115200 rdinit=/init panic=2 loglevel=7 net.ifnames=0 random.trust_cpu=on'
  -netdev user,id=lan,restrict=on,ipv6=off,hostfwd=tcp:127.0.0.1:<port>-10.0.2.15:80
  -device virtio-net-pci,netdev=lan,mac=52:54:00:04:17:01 -device virtio-rng-pci
```

One VM at a time; each VM ran for about 35 s and was powered off by the guest (`poweroff -f`);
`qemu.after.txt` shows no `DIH-1000X__B04-17-6000V` process afterwards.

## Directories

| Directory | What it is |
|---|---|
| `final/` | The archived run: output of `poc/reproduce.sh` started from an empty work directory (`reproduce.log`, 54 s wall clock including unpack and image build). Host port 42061. This is the run shown in `image/4_emulation.png` and `image/5_emulation.png`. |
| `earlier_runs/run1` | First attempt: the injection filename still contained `/` (`x;id>/tmp/pbi_inj.txt;.upg`) and the "forged" checksum was a single MD5. Result: the directory was created as `pbi_inj.txt;` (no injection) and the upload was rejected with "MD5 checkout failure" — which is how the path stripping and the double-MD5 were found. |
| `earlier_runs/run2` | Forged double-MD5 accepted and executed as root; the injection filename `x;id>$HOME/pbi_pwned.txt;.upg` still contained a `/` (inside `$HOME/…`), so that run injected nothing (directory `pbi_pwned.txt;`). |
| `earlier_runs/run3` | First fully successful run; `ls --time-style` is not supported by the guest BusyBox (usage text in `evidence.txt`). |
| `earlier_runs/run4` | Clean run of the same PoC (host port 56663), superseded by `final/` only because `poc/poc.py` was later changed to print the step header before the multipart line. |

Screenshots: `image/4_emulation.png` and `image/5_emulation.png` are rendered from `final/transcript.txt`,
`final/unauth_upgrade.raw` and `final/evidence.txt` by `poc/make_shots.py` (reproducible byte for byte).
`SHA256SUMS` covers this directory.

Files per run: `transcript.txt` (every HTTP request/response of `poc/poc.py`), `unauth_upgrade.raw`
(raw curl response of the anonymous request), `evidence.txt` (guest serial-console dump after the
PoC), `db_init.txt`, `tomcat_up.txt`, `console.log` (final only), `run.json`, `actual-commands.log`,
`qemu.before.txt` / `qemu.after.txt`, `poc.stdout`.

## Lab deviations from a real device (unchanged from the Codex record)

- No vendor OS/boot loader: Ubuntu jammy `5.15.0-1004-kvm` kernel, bionic user space and a throw-away
  MySQL 5.7.21 initialised from the package's own `6000V.sql`; the JDBC credentials in the guest copy
  of `6000V-jdbc.properties` were replaced by a random lab account (the vendor MySQL root password is
  therefore not used, and the `mysql -uroot -p… < 6000V.sql` branch was not exercised).
- `/usr/local/upgrades/bootpoc/{upgrade.sh,version.conf}` is a lab fixture created before Tomcat
  starts, to show the boot-time registration of `SystemServiceImpl.initUpgradeInfos()`.
- QEMU user networking with `restrict=on`; the guest is reachable only through 127.0.0.1.
- The PoC `upgrade.sh` files only write marker files; the vendor `upgrade.sh` (which replaces
  `/usr/jdk`, `/usr/tomcat`, `/usr/local/*` and reboots) was not executed.
