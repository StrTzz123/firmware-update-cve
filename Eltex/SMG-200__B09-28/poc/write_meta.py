#!/usr/bin/env python3
"""B09-28: write meta.json from the archived evidence (so that the verdicts quoted there are read from run.json)."""
import json, sys
from pathlib import Path

R = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent
run = json.loads((R / "emulation_evidence/glm_run/run.json").read_text())
rep = json.loads((R / "emulation_evidence/glm_run/repeat_run_run.json").read_text())
man = json.loads((R / "emulation_evidence/glm_run/forged_packages_manifest.json").read_text())
V = run["verdicts"]
assert all(V.values()) and all(rep["verdicts"].values()), (V, rep["verdicts"])
tf = "smg200_firmware_3.20.5.4900.bin -> image/smg200_initrd (64-byte uImage header, gzip, ext2) -> /usr/local/scripts/"

meta = {
    "id": "B09-28",
    "vendor": "Eltex",
    "product": "SMG-200",
    "firmware_file": "smg200_firmware_3.20.5.4900.bin",
    "firmware_version": "3.20.5 (build 3.20.5.4900)",
    "sha256": "32b67b6dafa670f81dfe25f3d8c61632add47ce8eec51de2acd2a401d3e50f5b",
    "title": "Eltex SMG-200 firmware update chain has no signature verification: /usr/local/scripts/test_firmware "
             "accepts a package when the MD5 of its image files equals image/image.hash shipped in the same package, "
             "then writes kernel/devtree/initrd to /boot/image and the package's fs/ tree to /tmp/fs, whose install "
             "script /etc/init.d/rc.params runs as root at the next boot; the package is fetched by unauthenticated "
             "network paths (networkd AutoUpdate: http, https with --no-check-certificate, tftp, ftp, DHCP 66/67/43; "
             "CLI firmware update; Web upload). Verified in QEMU with the unmodified vendor kernel, rootfs and init.",
    "cwe": "CWE-347 (Improper Verification of Cryptographic Signature); CWE-345 (Insufficient Verification of Data "
           "Authenticity); CWE-354 (Improper Validation of Integrity Check Value)",
    "cvss31": "7.5 CVSS:3.1/AV:A/AC:H/PR:N/UI:N/S:U/C:H/I:H/A:H (AC:H: firmware auto-update is disabled in the "
              "shipped cfg.yaml, so by default the attacker must be on-path during an administrator-initiated "
              "tftp/ftp/http update or supply the file; 8.8 with AC:L where the auto-update client is enabled)",
    "status": "confirmed",
    "screenshots": [
        {"file": "image/1.png",
         "source": tf + "test_firmware lines 135-152 (sha256 d218ad164b4e1c8c90455a486bd171df72b37ce01229e6984fd191bdf8c76d91)",
         "shows": "the only integrity check: image/image.hash is moved out of image/ (L138) and compared with "
                  "`cat * | md5sum` of the remaining, attacker-supplied files (L145-149); 'Hash correct' opens the write path"},
        {"file": "image/2.png",
         "source": tf + "etc/init.d/rc.params lines 3-19 (sha256 1edc69c8c66dc269b0fdcc3933ed37ba9545952400a8f464b479a9a9e0e1a575)",
         "shows": "at every boot the vendor init executes /tmp/fs/install -- the install script of the installed update "
                  "package -- as root"},
        {"file": "image/3.png",
         "source": "image/smg200_fs -> ./fs/networkd (ELF aarch64, stripped) -- LC_ALL=C strings -a -t x, "
                   "emulation_evidence/glm_run/networkd_strings_excerpt.txt",
         "shows": "AutoUpdate download commands (plain wget http, wget --no-check-certificate https, get_firmware tftp/ftp) "
                  "and the DHCP option 66/67/43 trigger ('catch DHCP 66/67/43 options', 'update by DHCP') with file offsets"},
        {"file": "image/4_emulation.png",
         "source": "QEMU full-system run, operator-console transcript (emulation_evidence/glm_run/transcript.txt, "
                   "excerpt_4_emulation.txt; raw hvc0.raw)",
         "shows": "control: vendor get_firmware tftp downloads the modified package with the vendor image.hash -> test_firmware "
                  "'Bad Hash', exit 3; PoC: same package with recomputed image.hash -> 'Hash correct', 'Firmware installed', exit 0"},
        {"file": "image/5_emulation.png",
         "source": "same run (transcript.txt and vendor serial console.log lines 3235-3238; excerpt_5_emulation.txt)",
         "shows": "forged files staged (/boot/image/* and /tmp/fs/install md5 = forged package), reboot, and the second boot "
                  "where rc.params -> /tmp/fs/install executes the attacker's line as uid=0(root)"},
    ],
    "emulation": {
        "level": "full_system",
        "status": "confirmed",
        "arch": "aarch64 (vendor Linux 4.4.52 kernel + vendor rootfs/init) on qemu-system-aarch64 10.2.1, "
                "-machine virt,gic-version=2 -cpu cortex-a72 -accel tcg -smp 2 -m 1024M",
        "command": "python3 -I poc/emu/extract.py <smg200_firmware_3.20.5.4900.bin> _work; python3 -I poc/emu/build_lab.py _work; "
                   "python3 -I poc/emu/vm_poc.py _work _work/out/run  -- boots: qemu-system-aarch64 -name B09-28-poc -machine "
                   "virt,highmem=off,gic-version=2 -cpu cortex-a72 -accel tcg -smp 2 -m 1024M -nodefaults -display none "
                   "-monitor none -serial file:console.log -chardev socket,id=obs,path=hvc0.sock,server=on,wait=off -device "
                   "virtio-serial-device -device virtconsole,chardev=obs -kernel smg200_kernel -initrd observed.gz -append "
                   "'console=ttyAMA0,115200 earlycon=pl011,0x09000000 loglevel=7 root=/dev/ram0 rw rootfstype=ext2 panic=1 "
                   "init=/lab-init' -drive file=emmc.raw,format=raw,if=none,id=emmc,snapshot=on -device virtio-blk-device,"
                   "drive=emmc -netdev user,id=lab,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.1,tftp=tftp/ "
                   "-device virtio-net-pci,addr=0x3,netdev=lab,mac=52:54:00:09:28:01; guest commands: "
                   "/usr/local/scripts/get_firmware tftp smg200_firmware_tampered_stale_hash.bin 192.168.1.1; "
                   "/usr/local/scripts/get_firmware tftp smg200_firmware_tampered.bin 192.168.1.1; md5sum /boot/image/* "
                   "/tmp/fs/install; reboot -f; cat /etc/lab_poc_marker /tmp/disk/lab/proof_after_reboot.txt",
        "observed": "vendor firmware up after %d s; control (vendor image.hash 75f793fa... kept): 'Bad Hash', "
                    "'Tested Errors. 3', exit 3, nothing written; PoC (image.hash recomputed to %s): 'Hash correct', "
                    "'Check firmware version...' (no comparison), 'Save Kernel/DevTree/Ramdisk/Filesystem/Filesystem-upd', "
                    "'Firmware installed', exit 0; md5 of /boot/image/* and /tmp/fs/install equal the forged package "
                    "(install %s, vendor %s); after reboot the vendor console shows 'Install fs...' followed by "
                    "'B09-28-PoC: attacker code executed as [uid=0(root) gid=0(root)] from /tmp/fs/install'. Repeated "
                    "twice with identical verdicts (repeat_run_*, repeat_run2_*). Total wall time %d s; no QEMU process left."
                    % (run["boot_seconds"], man["attacker_image_hash"], man["tampered_install_md5"],
                       man["vendor_install_md5"], run["wall_seconds"]),
        "screenshots": ["image/4_emulation.png", "image/5_emulation.png"],
        "reason": "emu_boot_probe.py cannot handle this rootfs (aarch64; ValueError: UCI package name 'cfg.yaml' is not "
                  "addressable on the uci bus), so the VM was booted directly with the vendor kernel. Lab scaffolding "
                  "only: eMMC = virtio-blk disk with four ext4 partitions aliased to /dev/mmcblk0p1-4, a root operator "
                  "shell on virtio-console hvc0 (/lab-init added to a copy of the rootfs image), QEMU slirp TFTP server "
                  "as the attacker's server (restrict=on). Not exercised: networkd AutoUpdate / DHCP 66/67/43 trigger, "
                  "Web /jx/firmware upload, bootloader update. U-Boot is not emulated: after the reboot QEMU loads the "
                  "original kernel/initrd, the replaced boot files were verified by md5.",
        "evidence_dir": "emulation_evidence/glm_run/ (this PoC run) and emulation_evidence/ (Codex bring-up: boot + login page)",
        "verdicts": V,
    },
    "notes": "Corrections to analysis_batch_09/runs/B09-28/report.md: (1) line numbers -- check_firmware_version is "
             "test_firmware:81-105 (skip `test ! -e $RD` at line 84), not 88-110/92-94; 'Bad Hash' at 278-282; "
             "/usr/bin/bootloader update is called at upd_bootloader:42 (not 58). (2) The claim 'zero hits for "
             "RSA_verify/EVP_Verify/EVP_DigestVerify/X509_verify/PEM_read_*Pub* in all binaries' holds only for the "
             "update-path programs: those strings exist in libcrypto.so.1.0.0, libssl.so.1.0.0, /bin/openssl, ssh-keygen, "
             "OpenLDAP tools and the Erlang crypto.so, and mgapp/cfgmngr import PEM_read_PUBKEY + RSA_public_decrypt "
             "(license handling, mgapp 0x635e4c/0x635ef8), not for firmware (poc/static_scan.py, 284 ELF files; "
             "poc/xref_pubkey.py). Verdict unchanged: no signature verification of updates, only the self-referential MD5. "
             "(3) Shipped cfg.yaml: AutoUpdate.enable yes, update_firmware no, update_config no, protocol ECS; the DHCP "
             "66/67/43 handler exists in networkd (strings 0x37d50/0x38060) but its gating was not verified. (4) The Codex "
             "emulation evidence only booted the firmware (web login reachable); the update PoC was run for this report. "
             "(5) Bootloader update (upd_bootloader md5 + raw write to /dev/mmcblk0boot0) and getapp/scpapp are static "
             "findings only. (6) The job ran on the Tsinghua server itself (ssh Tsinghua has no alias there); all "
             "artifacts were written on that server. _work/ was deleted after a final clean end-to-end rerun.",
}
(R / "meta.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
json.loads((R / "meta.json").read_text())
print("meta.json written:", len(meta["title"]), "chars title;", meta["emulation"]["status"], meta["emulation"]["level"])
