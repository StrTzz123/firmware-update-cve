# BirdDog MAKI Live — Unsigned update package XML (`PreWrcmd` / `sufcmd` / `PreTrancmd`) is run as root shell commands

| Field | Value |
|---|---|
| CVE ID | Pending (reserved) |
| CWE | CWE-78 (OS Command Injection), secondary CWE-347 (Improper Verification of Cryptographic Signature) |
| CVSS 3.1 | 7.2 `CVSS:3.1/AV:N/AC:L/PR:H/UI:N/S:U/C:H/I:H/A:H` (Web-UI path, admin login; see Impact for the other entry paths) |
| Affected firmware | `BD_MAKI_Live_FW6.1.116.zip` (`BD_MAKI_Live_FW6.1.116.img`, version 6.1.116, SigmaStar M6 / ARMv7 hard-float) |
| SHA-256 | zip `3afb8eefd5afa8f5a92d84679f3d0d86b71eea862441abdc5acfb61f5cad42f5`, inner `.img` `da5aeddb6afd717364865ee6b822f332323e2026977f97dbbc8c1a238d868c3c` |
| Vendor | BirdDog |
| Firmware ID | B05-03 |
| Report date | 2026-12-29 |

## Summary

The BirdDog MAKI Live firmware update package is a `CAKJFQSJ` container whose first record is an
XML manifest (`upgrade.xml`). The manifest has three "command" elements, `PreTrancmd`, `PreWrcmd`
and `sufcmd`, and the root daemons that process an update package pass the text of these elements
straight to `system()`. Nothing authenticates the package: there is no signature, MAC or key
anywhere in the container or the update code, only plain CRC32 values stored inside the package
itself. Whoever can hand a package to any update entry point therefore runs arbitrary commands as
root on the camera. This was confirmed dynamically: the unmodified vendor `/app/service/upgradeimg`
executed commands from a modified manifest in an emulated MAKI Live (QEMU, full system).

## Vulnerability Details

**Package format** (`poc/cakj.py list`). 24-byte header (`CAKJFQSJ`, two u32, version `6.1.116`),
then records of `name[64] | u32 size | pad to 128 | data[size]`: `upgrade.xml` (808 B at 0x18) and
five records all literally named `FlashPart` (ipl_cust 24268 B, ipl 29068 B, uboot 267672 B,
kernel 9613948 B, app UBI 59507260 B). Element lines of the vendor manifest (record 0; the
`<Part>` entries and comments are omitted):

```xml
<ModeName>BD_MAKI_Live_FW</ModeName>
<ModeNameCanBeUp>BD_MAKI_Live_FW</ModeNameCanBeUp>
<ModeNameCanBeUp>Q03ZW-MAKI</ModeNameCanBeUp>
<Version>0.0.0</Version>
<PreTrancmd>NULL</PreTrancmd>
<memtype>sys</memtype>
<PreWrcmd>echo 3 > /proc/sys/vm/drop_caches</PreWrcmd>
<sufcmd>NULL</sufcmd>
```

**Sink 1 - `/app/service/upgradeimg` `main()` (0x11384, Thumb; not stripped, sha256 `2c85870a…`).**
The updater `mmap`s the package, copies the 24-byte header without ever checking it (not even the
magic, 0x11588), walks the records from +0x18 and, for the record named `upgrade.xml`, parses the
XML in place with tinyxml2. For every `<PreWrcmd>` element it prints the text and, unless the text
is exactly `NULL`, calls `system()` on it (0x1179e-0x1180a). After the record loop - whether or not
the model check passed and whether or not the flash step succeeded - it does the same for every
`<sufcmd>` element (0x118ee-0x1196a), then unconditionally runs
`system("rm -rf /parameter0/sn_cfg;rm -rf /parameter1/sn_cfg;")` (0x11990). `<PreTrancmd>` is only
printed by this binary (0x11764-0x1179c).

![image](image/1.png)

![image](image/2.png)
**Sink 2 - `/app/lib/libbsp_upgrade_v2.so` (Web UI path).** `_up_packStream_AnalysePartBody_XML`
(0xf475) contains the same pattern: `FirstChildElement("PreWrcmd")`, `__choose(text, "NULL")`,
`system(text)` at 0xf760. `appmain` links this library and imports `UP_PackStream_Write`, its
streaming upgrader for `/api/system/upgrade-firmware`.

![image](image/3.png)

**Sink 3 - `/app/service/rdod` (cloud/P2P daemon, stripped).** rdod parses the manifest of a
received package itself and runs `<PreTrancmd>` through `system()` at 0x4061e once
`strcmp(text, "NULL")` at 0x405ec says it is not `NULL`.

**Why nothing stops it.** The only integrity check in the update chain is in
`libbsp_upgrade.so` `bspParseImgHead` (0x3369): magic `0xa2b2c2d2` (0x338c), then two
`BSP_GetCrc32` comparisons against `u32HeadCrc32` (+0x08, 0x33a2) and `u32ImgCrc32` (+0x34,
0x33b4), both stored in the attacker-supplied part header. No update-path binary imports any
signature primitive. `upgradeimg` applies no check at all to the manifest record.

**Entry points reaching the sinks** (call strings from the binaries):

| Entry | Caller | Sink |
|---|---|---|
| Web UI `POST /api/system/upgrade-firmware` (admin JWT) | `appmain` -> `libbsp_upgrade_v2.so` | `PreWrcmd` -> `system()` 0xf760 |
| Cloud/P2P daemon | `rdod`: `/app/service/upgradeimg /var/upfile.img` (plus its own `PreTrancmd` handling) | `upgradeimg` `PreWrcmd` / `sufcmd` |
| USB stick | `usbupapp`: `tar -xzvf /var/usbupimg.tgz -C /dev`, `/app/service/upgradeimg %s` | `upgradeimg` `PreWrcmd` / `sufcmd` |

All of these run as root (`/app/shell/start.sh` is started by `/etc/init.d/rcS`). Preconditions on
the device: the start-up lock `/var/uppartnow` must be absent, which is the steady state after
`appmain` is up (it creates the lock at start-up and removes it in `SetMcuCondition`).

## Proof of Concept

The PoC changes nothing but the two command fields of the vendor manifest and rebuilds the package
(`poc/evil_upgrade.xml` differs from the vendor `upgrade.xml` in lines 11 and 18 only); the five
`FlashPart` records stay byte-identical:

```sh
export PATH=$HOME/.local/go/bin:$HOME/.conda/envs/iotverify/bin:$PATH   # ubireader_extract_files
mkdir -p _work && unzip -p BD_MAKI_Live_FW6.1.116.zip 'BD_MAKI_Live_FW6.1.116/BD_MAKI_Live_FW6.1.116.img' > _work/maki.img
python3 -I poc/cakj.py rebuild-xml _work/maki.img poc/evil_upgrade.xml _work/poc.img   # 5/5 records unchanged
python3 -I poc/emu/unpack_rootfs.py _work/maki.img _work                            # vendor / + /app staging tree
python3 -I poc/emu/run_poc.py _work/maki.img _work/poc.img _work _work/out            # boots QEMU, runs the PoC
```

On a real device the equivalent is to place `poc.img` where an entry point picks it up (USB
upgrade file, or the upload path used by the Web UI / cloud) and trigger the upgrade; the next
section shows what the vendor updater does with it.

## Emulation Verification

- **Level**: full-system QEMU 10.2.1 (`qemu-system-arm -M virt -cpu cortex-a15 -m 768M`, TCG),
  32-bit ARM hard-float user space from the firmware: vendor initramfs as `/`, vendor UBI
  `customer` volume as `/app`, vendor `/init` (BusyBox init) -> `/etc/inittab` ->
  `/etc/init.d/rcS` -> vendor `/app/shell/start.sh`, Debian `6.1.0-50-armmp` compat kernel.
- **Command** (saved in `emulation_evidence/poc_run/qemu.cmd`):

```
qemu-system-arm -name B05-03-poc -M virt,highmem=off -cpu cortex-a15 -smp 2 -m 768M -accel tcg \
  -nodefaults -no-user-config -display none -monitor none -serial stdio -no-reboot \
  -kernel ~/datasets/kernels/arm_virt/vmlinuz-6.1.0-50-armmp -initrd <report_dir>/_work/virt.cpio.gz \
  -append 'console=ttyAMA0,115200 earlycon=pl011,mmio32,0x09000000 loglevel=7 rdinit=/preinit panic=-1 mma_heap=mma_heap_name0,miu=0,sz=0x8000000' \
  -netdev user,id=lan,restrict=on,ipv6=off,net=192.168.0.0/24,host=192.168.0.2 -device virtio-net-device,netdev=lan,mac=52:54:00:05:03:01
```

- **What differs from a device**: the compat kernel has no SigmaStar media drivers, so two `rcS`
  steps that need the NAND (`srv_upgrade`, `guide_param`) are replaced by an `echo`; there is no
  `/dev/mtd*`; `appmain` aborts at `MI_SYS_Init`, leaving its start-up lock `/var/uppartnow`
  behind, which the lab driver removes before invoking `upgradeimg` (the state a booted device is
  in). A `/parameter0/MACAddress` file is supplied so `start.sh` reaches line 222. No vendor binary
  was modified: the guest prints the sha256 of `upgradeimg` (`2c85870a…`, identical to the host).
- **Observed** (`emulation_evidence/poc_run/transcript.txt`, 55 s VM, one VM at a time, terminated
  by the runner, no QEMU process left):

| Run | Package | Result on the serial console |
|---|---|---|
| 1 | crafted `poc.img` (sha256 `38393e39…`) | `PreWrcmd echo "B05-03 PreWrcmd executed by upgradeimg as uid=$(id -u)" > /tmp/b05-03-prewrcmd.txt`, five `BSP_GetBootMode error` lines (no flash in the VM), then `sufcmd echo "…sufcmd…" > /tmp/b05-03-sufcmd.txt`; exit code 0; **2 marker files, both reading `uid=0`** |
| 2 (control) | original vendor package | `PreWrcmd echo 3 > /proc/sys/vm/drop_caches` and `sufcmd NULL`; exit code 0; 0 marker files |

![image](image/4_emulation.png)

![image](image/5_emulation.png)
| Claim | Static | Dynamic |
|---|---|---|
| `upgradeimg` runs `<PreWrcmd>` text via `system()` as root, before the flash step | 0x1179e-0x1180a | confirmed (RUN 1, marker 1) |
| `upgradeimg` runs `<sufcmd>` text even though the flash step failed | 0x118ee-0x1196a | confirmed (RUN 1, marker 2) |
| Vendor's own `PreWrcmd` is executed, `NULL` is skipped | - | consistent (RUN 2) |
| Manifest change needs no other package change | - | confirmed (5/5 records byte-identical) |
| CRC32 / flash write of the parts | `bspParseImgHead` 0x3369 | not reached (no MTD in the VM) |
| Web UI -> `libbsp_upgrade_v2.so` sink, `rdod` and `usbupapp` call paths | see above | not exercised: `appmain` dies at `MI_SYS_Init` and the vendor `httpd` never serves under the compat kernel (earlier pass: `emulation_evidence/README_run.md`) |

## Impact

Arbitrary command execution as root from any party that can supply an update package: full
compromise of the camera (persistent code in the writable `/app` UBI volume or in the boot chain,
which the same package can also replace), use as a foothold on the LAN, and disabling of the device.
The absence of any package signature also allows modified and older firmware to be installed
(version comparison in `bspParseImgHead` is equality-only, so downgrades are accepted).

CVSS: the 7.2 above assumes the network-reachable Web UI with its required administrative login
(the firmware documents the default `admin/admin123` in `web/user/web_user.xml` and ships the JWT
signing key `web/cert/jwt_es256.pri.pem`, which are separate weaknesses). USB path:
`AV:P/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H` = 6.8. If the cloud/P2P channel of `rdod` can be spoofed
(its authentication was not reversed and `rdod` imports no crypto library), the vector becomes
`AV:N/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H` = 8.1.

## Suggested Remediation

1. Sign the update package (e.g. Ed25519/RSA-PSS over a digest of all records including the
   manifest) with a vendor key stored in OTP or the boot loader, and verify the signature in every
   update entry point (`upgradeimg`, `libbsp_upgrade_v2.so`, `rdod`, `usbupapp`) before any
   manifest element is acted on.
2. Remove the `PreTrancmd` / `PreWrcmd` / `sufcmd` shell-command elements, or map them to a fixed
   whitelist of internal operations that the updater performs itself; never pass package content to
   `system()` / `popen()`.
3. Reject downgrades (monotonic version counter) and give each device a unique JWT key instead of
   the shared key shipped in the image.

## References

- Firmware URL: https://birddog.tv/wp-content/uploads/2025/08/BD_MAKI_Live_FW6.1.116.zip
- Firmware ID: B05-03
- Evidence: `emulation_evidence/poc_run/` (this report's QEMU run: serial console, transcript, qemu
  command, state, SHA256SUMS) and the other files of `emulation_evidence/` (earlier boot pass).

## Verification notes

Re-verified against the firmware image (read-only) with `poc/cakj.py`, `llvm-objdump` and the QEMU
run above. Deviations from `analysis_batch_05/runs/B05-03/report.md`:

1. `PreTrancmd` is **not** passed to `system()` by `upgradeimg`; that binary only prints it
   (0x11764-0x1179c). The `PreTrancmd` sink is in `rdod` (0x4061e). `PreWrcmd` (0x1180a) and
   `sufcmd` (0x1196a) in `upgradeimg` are confirmed as reported.
2. The same `PreWrcmd` -> `system()` sink also exists in `libbsp_upgrade_v2.so` (0xf760), i.e. the
   Web UI path; the original report listed it only for `upgradeimg`.
3. All five data records are named `FlashPart` in the container; `ipl_cust_upg.bin` etc. are only
   the `SelectFile` attribute values in the manifest. Record offsets and sizes match the report.
4. Additional facts: the 24-byte container header is never validated (not even the magic);
   `PreWrcmd`/`sufcmd` run regardless of the model check result; `upgradeimg` refuses to run while
   `/var/uppartnow` exists.
5. The CRC32-only finding (`NO_VERIFY`) was re-checked statically in `bspParseImgHead` and is
   consistent; it was not reached dynamically because the VM has no flash.
6. The earlier emulation pass in `emulation_evidence/` only proves a partial boot (static Web
   assets via the firmware's lighttpd); it did not exercise the vulnerability. The dynamic proof is
   the `upgradeimg` run added here.
