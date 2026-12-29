#!/usr/bin/env python3
"""Unpack a KILOFIRM "wukong" firmware image (Kiloview N40, B06-11), read-only, Python stdlib only.

Container layout (verified on firmware-N40-kiloview-3.10.0012.0315-20261109.bin):
  0x000-0x171  plaintext header, 15 lines  #>>BEGIN-FIRMWARE-CHECK<< ... #>>END-FIRMWARE-CHECK<<
  0x172-EOF    payload = ustar archive XORed with a 256-byte periodic keystream derived from CHA
  The keystream is exposed verbatim by the zero padding at the end of the tar archive.

usage: python3 -I unpack_firmware.py <firmware.bin> <out_dir>
writes <out_dir>/{header.txt, update.sh, rootfs.checksum, boot.checksum, rootfs.tar.gz, boot.tar.gz,
                   boot/* (BOOT.BIN, uImage, system.dtb, rootfs.cpio.gz.u-boot, ...), initramfs.cpio}
"""
import gzip
import hashlib
import io
import os
import struct
import sys
import tarfile

END = b"#>>END-FIRMWARE-CHECK<<\n"


def recover_keystream(payload):
    """256-byte keystream K[i] = K[i mod 256], read from three identical consecutive blocks."""
    n = len(payload)
    for off in range(n - 0x4000, n - 768):
        if payload[off:off + 256] == payload[off + 256:off + 512] == payload[off + 512:off + 768]:
            key = payload[off:off + 256]
            for rot in range(256):
                ks = key[rot:] + key[:rot]
                if bytes(payload[i] ^ ks[i % 256] for i in range(13)) == b"rootfs.tar.gz":
                    return ks
    raise SystemExit("keystream not found")


def main():
    fw, out = sys.argv[1], sys.argv[2]
    os.makedirs(out, exist_ok=True)
    data = open(fw, "rb").read()
    end = data.index(END) + len(END)
    header, payload = data[:end], data[end:]
    open(os.path.join(out, "header.txt"), "wb").write(header)
    print("sha256(file)   ", hashlib.sha256(data).hexdigest())
    print("header        ", end, "bytes; payload", len(payload), "bytes")
    print("md5(payload)  ", hashlib.md5(payload).hexdigest(), "(header CHECKSUM)")
    ks = recover_keystream(payload)
    rep = (ks * (len(payload) // 256 + 1))[:len(payload)]          # plain = payload XOR ks[i mod 256]
    plain = (int.from_bytes(payload, "little") ^ int.from_bytes(rep, "little")).to_bytes(len(payload), "little")
    print("plain         md5=%s, starts with %r, ustar magic at +0x101: %r"
          % (hashlib.md5(plain).hexdigest(), plain[:13], plain[257:262]))
    tf = tarfile.open(fileobj=io.BytesIO(plain), mode="r:")
    for m in tf.getmembers():
        b = tf.extractfile(m).read()
        print("tar member    %-18s %11d bytes  md5=%s" % (m.name, len(b), hashlib.md5(b).hexdigest()))
        with open(os.path.join(out, m.name), "wb") as f:
            f.write(b)
    bdir = os.path.join(out, "boot")
    os.makedirs(bdir, exist_ok=True)
    bt = tarfile.open(fileobj=io.BytesIO(tf.extractfile("boot.tar.gz").read()), mode="r:gz")
    for m in bt.getmembers():
        if m.isreg():
            with open(os.path.join(bdir, os.path.basename(m.name)), "wb") as f:
                f.write(bt.extractfile(m).read())
    ub = open(os.path.join(bdir, "rootfs.cpio.gz.u-boot"), "rb").read()
    assert struct.unpack_from(">I", ub, 0)[0] == 0x27051956, "not a u-boot legacy image"
    print("initramfs     uImage '%s', %d bytes -> initramfs.cpio" % (ub[32:64].rstrip(b"\0").decode(), len(ub)))
    with open(os.path.join(out, "initramfs.cpio"), "wb") as f:
        f.write(gzip.decompress(ub[64:]))


if __name__ == "__main__":
    main()
