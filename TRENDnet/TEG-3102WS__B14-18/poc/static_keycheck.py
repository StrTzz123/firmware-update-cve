#!/usr/bin/env python3
"""Static, read-only verification of the TLS key material shipped in the firmware.

Usage: python3 -I static_keycheck.py <firmware.zip> <dir written by unpack_fw.py>
Prints where device.key / device.crt sit inside the image and proves (with openssl) that
the shipped private key belongs to the shipped *.trendnet.com certificate.
"""
import hashlib, json, os, shutil, subprocess as sp, sys, zipfile


def sh(args):
    r = sp.run(args, capture_output=True, text=True)
    return (r.stdout + r.stderr).rstrip("\n")


def cpio_member(blob, name):
    pos = 0
    while pos + 110 <= len(blob):
        f = [int(blob[pos + 6 + 8 * k:pos + 14 + 8 * k], 16) for k in range(13)]
        mode, size, namesize = f[1], f[6], f[11]
        nm = blob[pos + 110:pos + 110 + namesize - 1]
        off = (pos + 110 + namesize + 3) & ~3
        if nm == name:
            return pos, off, size, mode
        pos = (off + size + 3) & ~3
    raise SystemExit("member not found: %r" % name)


def main():
    fw, x = sys.argv[1], sys.argv[2]
    root = os.path.join(x, "rootfs")
    info = json.load(open(os.path.join(x, "unpack_info.json")))
    key, crt = os.path.join(root, "etc/ssl/certs/device.key"), os.path.join(root, "etc/ssl/certs/device.crt")
    openssl = shutil.which("/usr/bin/openssl") or shutil.which("openssl")
    print("$ sha256sum %s" % os.path.basename(fw))
    print("%s  %s" % (hashlib.sha256(open(fw, "rb").read()).hexdigest(), os.path.basename(fw)))
    print("$ python3 -I poc/unpack_fw.py %s --out <extract_dir>    # key facts from unpack_info.json" % os.path.basename(fw))
    print("  zip member %s  size %d  sha256 %s" % (info["imag"]["name"], info["imag"]["size"], info["imag"]["sha256"]))
    print("  CreateImage header: magic %s company=%s version=%s data_crc=%s" % (
        info["imag_header"]["magic"], info["imag_header"]["company"], info["imag_header"]["version"], info["imag_header"]["data_crc"]))
    print("  vmlinux.raw %d bytes (LZMA payload of image/series_vmlinux.bix), gzip/newc CPIO at %s: %d bytes, %d entries" % (
        info["vmlinux"]["size"], info["vmlinux"]["cpio_offset"], info["vmlinux"]["cpio_size"], info["cpio_entries"]))
    cpio = open(os.path.join(x, "init.cpio"), "rb").read()
    for name in (b"etc/ssl/certs/device.key", b"etc/ssl/certs/device.crt"):
        hpos, off, size, mode = cpio_member(cpio, name)
        print("  cpio member %-24s header@0x%06x data@0x%06x size=%d mode=%o" % (name.decode(), hpos, off, size, mode & 0o7777))
    print()
    print("$ cat rootfs/etc/ssl/certs/device.key | head -1        # PKCS#1, no passphrase")
    print(open(key).read().splitlines()[0])
    print("$ openssl x509 -in rootfs/etc/ssl/certs/device.crt -noout -subject -issuer -serial -dates -fingerprint -sha256 -ext subjectAltName")
    print(sh([openssl, "x509", "-in", crt, "-noout", "-subject", "-issuer", "-serial", "-dates", "-fingerprint", "-sha256", "-ext", "subjectAltName"]))
    def modulus_sha256(cmd, path):  # byte-identical to `openssl <cmd> ... -modulus | sha256sum`
        out = sp.run([openssl, cmd, "-in", path, "-noout", "-modulus"], capture_output=True).stdout
        return "%s  -" % hashlib.sha256(out).hexdigest()
    print("$ openssl rsa  -in rootfs/etc/ssl/certs/device.key  -noout -modulus | sha256sum    # modulus from the PRIVATE KEY")
    print(modulus_sha256("rsa", key))
    print("$ openssl x509 -in rootfs/etc/ssl/certs/device.crt -noout -modulus | sha256sum    # modulus from the CERTIFICATE")
    print(modulus_sha256("x509", crt))
    print("$ grep -rn 'device.key' rootfs/etc/rc rootfs/bin/uhttpd_process_change.sh")
    print(sh(["grep", "-n", "device.key", os.path.join(root, "etc/rc"), os.path.join(root, "bin/uhttpd_process_change.sh")]))


if __name__ == "__main__":
    main()
