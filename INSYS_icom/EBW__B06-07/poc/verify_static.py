#!/usr/bin/env python3
"""Static re-verification of the INSYS icom EBW 2.12.22 update-chain evidence.

usage: python3 -I verify_static.py <rootfs_dir>      (rootfs = extracted initramfs, e.g. _work/ebw)

Prints the file offset of every update-related string inside lib/libmoros.so, the web
update texts, the cron/auto_update wiring, the SMS trigger strings and the result of a
whole-rootfs scan for signature-verification symbols.
"""
import os
import re
import sys

KEYS = [
    # --- web upload path (cgi_c_update / cgi_c_write_image) ---
    b"/usr/bin/md5sum -c /tmp/update/image.md5 > /dev/null 2>&1",
    b"/usr/bin/md5sum /tmp/update/image",
    b"MD5 checksum: %s",
    b"UPDATE_CALCULATION",
    b"/usr/bin/write_flash /tmp/update/image /dev/mtd_initramfs > /dev/null 2>&1 &",
    b"/usr/bin/write_flash /tmp/update/image /dev/mtd_cramfs > /dev/null 2>&1 &",
    b"/bin/dd if=/tmp/update/image of=/dev/part_oem",
    b"rm -rf /usr/app/*",
    b"tar -x -C /usr/app -f /tmp/update/image",
    b"Started %s update",
    b"Filename: %s",
    b"UPDATE_FAILED",
    b"UPDATE_PROCEED",
    b"5; URL=cgi_c_update_progress",
    # --- device-side checks that do exist (format / model, not authenticity) ---
    b"Update failed, file content is wrong",
    b"Update failed, file contains firmware for another device",
    b"RSMALL_Kernel",
    b"rLTE_Kernel",
    b"Data-QLMW",
    b"ExtApp",
    b"/tmp/update/image",
    b"/tmp/update/image.md5",
    # --- auto_update path ---
    b"/usr/bin/wget -T 120 http://",
    b".tar.gz -O /tmp/update/file -q",
    b"/bin/tar -zxf /tmp/update/file -C /tmp/update/",
    b"Downloaded %s.tar.gz",
    b"Downloaded %s%s.tar.gz",
    b"/usr/bin/md5sum /tmp/update/%s > /tmp/update/md5",
    b"/tmp/update/%s.md5",
    b"Update failed, MD5 checksum wrong",
    b"/usr/bin/md5sum -c data.md5",
    b"/dev/mtd_initramfs",
    b"/sbin/reboot -d1 &",
    b"Update succeeded, new system image installed",
    b"Update succeeded, new data image installed",
    b"/usr/bin/flashcp %s %s;/bin/echo $? > /tmp/auto_update",
    b"/usr/bin/flashcp -s 65535 %s %s",
    b"/etc/boot_env",
    b"serialnumber=",
    b"image-id",
    b"Could not ping update server",
    b"Started auto update",
    b"A manual update is in progress, delaying autoupdate",
    b"/usr/bin/auto_update",
    b"Started automatic update due to SMS from %s",
    b"Received SMS without password from %s",
    b"Received SMS with wrong password from %s",
    # --- the only openssl use: symmetric Blowfish, no signatures ---
    b"/cramfs/openssl bf -in /tmp/update/image -out /tmp/z -d -k %s",
    b"/cramfs/openssl bf -in /tmp/x.gz -out /tmp/x -e -k %s",
    b"/cramfs/openssl bf -in /support.tar.gz -out /var/web/support.bin -e -k %s",
]

SIG_PATTERNS = [rb"RSA_verify", rb"EVP_Verify", rb"EVP_DigestVerify", rb"ECDSA_verify",
                rb"RSA_public_decrypt", rb"openssl dgst", rb"gpg", rb"ucert", rb"fwtool",
                rb"signature", rb"Signature", rb"ed25519", rb"libsodium", rb"\x20\x83\xb8\xed",
                rb"BEGIN (RSA |EC )?PUBLIC KEY", rb"X.509", rb"ca-certificates", rb"\.crt\b", rb"\.pem\b"]
SIG_ELF = [b"RSA_verify", b"EVP_Verify", b"EVP_DigestVerify", b"ECDSA_verify", b"RSA_public_decrypt"]


def main():
    root = sys.argv[1]
    lib = open(os.path.join(root, "lib", "libmoros.so"), "rb").read()
    print(f"lib/libmoros.so: {len(lib)} bytes")
    for k in KEYS:
        offs = [hex(m.start()) for m in re.finditer(re.escape(k), lib)]
        print(f"  lib/libmoros.so {','.join(offs) if offs else 'NOT FOUND':28s} {k.decode('latin1')}")
    print("\n-- whole-rootfs scan for signature-verification symbols --")
    hits = 0
    scanned = 0
    for dp, dn, fn in os.walk(root):
        for f in fn:
            p = os.path.join(dp, f)
            if os.path.islink(p) or not os.path.isfile(p):
                continue
            try:
                d = open(p, "rb").read()
            except OSError:
                continue
            scanned += 1
            for s in SIG_ELF:
                if s in d:
                    print("  HIT", s.decode(), p)
                    hits += 1
            if b"\x7fELF" in d[:4] and b"\x20\x83\xb8\xed" in d:
                print("  HIT reflected CRC32 polynomial constant 0xEDB88320 (keyless) in", p)
                hits += 1
    print(f"  scanned {scanned} regular files: {hits} hits")
    for p in ["var/web/e", "etc/crontab", "usr/bin/startup_moros", "usr/bin/oem_installer",
              "etc/sms.config", "etc/htpasswd_moros", "etc/htpasswd_insys_icom", "etc/httpd",
              "etc/inittab", "etc/rc", "usr/bin/daemon_start"]:
        fp = os.path.join(root, p)
        if os.path.isfile(fp):
            d = open(fp, "rb").read()
            print(f"\n== {p} ({len(d)} bytes) ==")
            if len(d) < 6000:
                for i, line in enumerate(d.decode("latin1").split("\n"), 1):
                    if line.strip():
                        print(f"{i:5d}| {line.rstrip()}")
            else:
                for i, line in enumerate(d.decode("latin1").split("\n"), 1):
                    if re.search(r"UPDATE|update|md5|MD5|firmware|Firmware|cgi_c_update", line):
                        print(f"{i:5d}| {line.strip()[:400]}")


if __name__ == "__main__":
    main()
