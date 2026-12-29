#!/usr/bin/env python3
"""B15-26: write meta.json for the report (keeps the JSON valid and the text in one place)."""
import json
import sys
from pathlib import Path

out = Path(sys.argv[1]) / "meta.json"
meta = {
    "id": "B15-26",
    "vendor": "Htek",
    "product": "UC920U",
    "title": "Firmware update packages are accepted with only a key-less additive checksum and MD5 "
             "(no signature), so forged firmware is installed",
    "cwe": "CWE-494, CWE-347",
    "cvss31": "8.8 CVSS:3.1/AV:A/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H "
              "(PR:N rests on the static finding that the /upgrade_upload handler has no session check; "
              "6.8 with PR:H if admin credentials turn out to be required)",
    "status": "confirmed",
    "screenshots": ["image/1.png", "image/2.png", "image/3_emulation.png", "image/4_emulation.png",
                    "image/5_emulation.png"],
    "screenshot_captions": {
        "image/1.png": "usr/bin/voip: UpgradeImpl_CheckRomFile @ voip+0x18de64 on the apply-firmware path - "
                       "length formula, then hl_common_file_check; no signature step",
        "image/2.png": "usr/bin/voip: hl_common_file_calcAddValue / hl_common_file_check - u16 sum must be 0, "
                      "plain MD5 with two fixed constants compared against head[0x3f0]",
        "image/3_emulation.png": "qemu-arm: vendor gate on fw920U.rom (accepted), tampered.rom (AddSum err) and "
                                 "tampered_sumfix.rom (Digest check Fail)",
        "image/4_emulation.png": "qemu-arm: forged.rom with the replaced overlay binary accepted by the vendor gate; "
                                 "the PoC bind shell runs under qemu-arm",
        "image/5_emulation.png": "full-system record of the earlier Codex run: NoWebDaemon, only telnetd listens, "
                                 "voip restart loop - HTTP entry point not reachable in emulation"
    },
    "sha256": "e873077c388819d6bb97fbca1cf235e530fc3ac8455ccc8488074fb497cf49f5",
    "sha256_inner_image": "9d1bd22667cae8cb55998029cf3469f4786695d0642704045190342c2945c9ad",
    "file_url": "https://fm.htek.com/rs/fw/elpis/htek/fw920U_2.42.6.7.123_20260306.zip",
    "firmware_file": "/home/tangzhizhuo/FirmwareUpdateAudit/downloads/batch_15/htek/fw920U_2.42.6.7.123_20260306.zip",
    "report_date": "2026-12-29",
    "emulation": {
        "level": "user_mode",
        "status": "partially_confirmed",
        "arch": "armel (ARMv7 EABI5 soft-float, DSPG dvf99 Yocto rootfs with glibc); qemu-arm 10.2.1 user mode; "
                "the earlier full-system record uses qemu-system-arm -M virt,highmem=off -cpu cortex-a15 with "
                "vmlinuz-6.1.0-50-armmp",
        "command": "python3 poc/emu/make_harness.py _work/rootfs _work/l2   (entry-patch copy of usr/bin/voip; "
                   "e_entry -> stub calling UpgradeImpl_CheckRomFile 0x18de64, log sink redirected to write(2)); "
                   "poc/emu/run_matrix.sh _work/rootfs _work/l2/voip_harness _work/fw/920U/fw920U.rom _work/poc, "
                   "per container: bwrap --unshare-net --ro-bind / / --tmpfs /mnt -- sh -c 'cp <rom> /mnt/rom.bin "
                   "&& exec qemu-arm -L <rootfs> voip_harness /mnt/rom.bin'; "
                   "poc/emu/run_backdoor.sh <rootfs> overlay_wpa_supplicant (unshare -Urn; qemu-arm -L rootfs)",
        "observed": "fw920U.rom: 'I/R_CHECK: (879) hl_common_file_check /mnt/rom.bin 1', 'FileLen 19384718, acc 0x0', "
                    "'I/R_CHECK: (993) File  Digest check OK', 'UpgradeImpl_CheckRomFile ret=0x00000000'. "
                    "tampered.rom (byte 0x700000 flipped, header kept): 'FileLen 19384718, acc 0x100', "
                    "'E/R_CHECK: (935) File 0x0 AddSum err', 'E/UPGRADE: (3422) [Upgrade.c] ROM file Check Fail!', "
                    "ret=0xfffffffe. tampered_sumfix.rom (sum rebalanced, MD5 stale): 'File Digest check Fail! Old MD5 "
                    "Digest is 6e 1a 06 3f ... 93', 'File  New Digest is a8 ab fa 19 ... ec', ret=0xfffffffe. "
                    "forged.rom (about 41.2 MB; RES_COM.zip rebuilt with overlay/wpa_supplicant replaced by the PoC "
                    "bind shell; length word, checksum and MD5 recomputed): 'FileLen 20603565, acc 0x0', "
                    "'I/R_CHECK: (993) File  Digest check OK', ret=0x00000000, exit status 0. "
                    "PoC overlay binary under qemu-arm in a private netns: 'connected to 127.0.0.1:1337', "
                    "'uid=0(root) ...', 'BACKDOOR-SHELL-OK'.",
        "screenshots": ["image/3_emulation.png", "image/4_emulation.png", "image/5_emulation.png"],
        "reason": "Confirmed dynamically: the firmware's own gate (unmodified code) enforces length word, 16-bit "
                  "additive sum and plain MD5, rejects a modified image whose header was not recomputed, and "
                  "accepts a fully attacker-rebuilt container once those key-less values are recomputed. "
                  "Not exercised: the HTTP upload (full-system QEMU boots the rootfs to runlevel 5 but the vendor "
                  "daemon /usr/bin/voip, which embeds the web server, crash-loops on the missing DSPG hardware - "
                  "emu_boot_probe: NoWebDaemon, only telnetd :23 listens), the unpack/overlay/UBI flash write and "
                  "activation (no UBI or NAND device in the emulated machine), and the state of auto-provisioning. "
                  "Accommodations in the harness: entry point and two instructions of the log sink routine changed "
                  "(poc/emu/evidence/harness_diff.txt), ROM staged on a tmpfs because the firmware's 32-bit stat() "
                  "fails with EOVERFLOW on CephFS."
    },
    "notes": "Re-verified against the real firmware (zip sha256 e873077c..., 920U/fw920U.rom sha256 9d1bd226..., "
             "usr/bin/voip sha256 142f54e4...). CORRECTION to analysis_batch_15/runs/B15-26: the report says the 16 "
             "bytes at rom 0x3f0 have an unknown purpose with no code verifying them and that the third step of "
             "UpgradeImpl_CheckRomFile is an fopen check. In fact voip+0x18de64 calls hl_common_file_check(path, 1) "
             "(voip+0x4a8bd8), which enforces a 16-bit big-endian additive sum of 0 over the file and a plain MD5 "
             "(computed with bytes 0x04..0x07 := f5cabcbc and 0x3f0..0x3ff := b2cecafd09cac7b7f1ccf9caac09b7e2) "
             "against head[0x3f0:0x400]; both reproduced on the vendor file and observed in the vendor's own log "
             "lines under qemu-arm. The verdict (no signature, no key - CWE-494) stands; a modified image needs its "
             "checksum and MD5 recomputed, which poc/emu/romtool.py does without any secret. The same gate is in the "
             "identical usr/bin/voip of UC926S (B14-01), whose report describes the gate as doing no digest check. "
             "Further corrections: gate signature (path, head buffer) returning 0 / -2 (not -3; -3 is the MutiRom head "
             "comparison at voip+0x19918c); size from stat() (voip+0x4873c4) not ftell; header read via voip+0x48ac20; "
             "index entries are >u32 off/2, >u32 len/2, 22-byte name (30 bytes); XOR constant 0x9f9f9f9f is loaded at "
             "voip+0x199578 from voip+0x1995dc and belongs to the MutiRom path; rootfs_dspg.bin has a 0x200-byte header "
             "of the same kind (MD5 at 0x1f0 = f74573b835d579428e1c58602a9e6563). /upgrade_upload handler voip+0x314a8 "
             "(URI literal voip+0x2e768) contains none of the four call sites of the session check voip+0x4928c "
             "(0x3364c, 0x33884, 0x36910, 0x36974) - static only, not verified dynamically. Not verified: web upload "
             "without a session, auto-provisioning defaults, TLS validation of HTTPS/TR-069 downloads, application of "
             "the overlay item after unpacking, bootloader (not in the sample). Evidence and scripts: poc/, "
             "poc/emu/evidence/, emulation_evidence/ (full-system record of the earlier Codex run)."
}
out.write_text(json.dumps(meta, indent=1, ensure_ascii=False) + "\n")
json.loads(out.read_text())
print("wrote", out)
