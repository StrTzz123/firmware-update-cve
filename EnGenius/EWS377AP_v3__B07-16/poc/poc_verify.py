#!/usr/bin/env python3
"""Show what is different between the vendor image and an attacker-built one (B07-16).

usage: poc_verify.py <vendor.bin> <forged.bin> <scratch-file-for-the-rootfs.sqsh>

 - how many payload bytes differ,
 - whether the attacker's /etc/rc.local line is really inside the SquashFS of the forged image
   (the ubi_rootfs volume is de-spliced from the UBI image LEB by LEB; `unsquashfs` must be in PATH).
"""
import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import senaofw  # noqa: E402

PEB, DATA_OFF, FIRST_PEB, NLEB = 131072, 4096, 46, 149


def main():
    vendor, forged, sqsh_out = (Path(p) for p in sys.argv[1:4])
    a, b = vendor.read_bytes(), forged.read_bytes()
    print('vendor image      %s  %d bytes' % (hashlib.sha256(a).hexdigest(), len(a)))
    print('attacker-built    %s  %d bytes' % (hashlib.sha256(b).hexdigest(), len(b)))
    hdr_a, pay_a = senaofw.decode(a)
    hdr_b, pay_b = senaofw.decode(b)
    print('header md5sum     vendor %s  ->  attacker-built %s' % (hdr_a['md5sum'], hdr_b['md5sum']))
    print('md5(decoded payload)  vendor %s  ->  attacker-built %s' % (
        hashlib.md5(pay_a).hexdigest(), hashlib.md5(pay_b).hexdigest()))
    print('header fields kept from the vendor image: vendor_id=%d product_id=%d version=%s model=%s' % (
        hdr_b['vendor_id'], hdr_b['product_id'], hdr_b['version'], hdr_b['capwap']['model']))
    diff = sum(x != y for x, y in zip(a, b))
    print('bytes that differ from the vendor image: %d of %d (%.1f%%)' % (diff, len(a), 100.0 * diff / len(a)))
    for node, inf in senaofw.fit_images(pay_a).items():
        off, n = inf['data']
        changed = sum(x != y for x, y in zip(pay_a[off:off + n], pay_b[off:off + n]))
        print('  FIT image %-28s %9d bytes, %9d changed, hash@1 %s -> %s' % (
            node.split('/')[-1][:28], n, changed, inf['value'][0].hex(),
            senaofw.fit_images(pay_b)[node]['value'][0].hex()))
    # de-splice ubi_rootfs (static volume, 149 LEBs) out of the forged UBI image
    off, n = senaofw.fit_images(pay_b)[[k for k, v in senaofw.fit_images(pay_b).items()
                                        if v.get('description') == 'openwrt-ipq-ipq807x-ubi-root.img'][0]]['data']
    ubi = pay_b[off:off + n]
    vol = b''.join(ubi[(FIRST_PEB + i) * PEB + DATA_OFF:(FIRST_PEB + i) * PEB + DATA_OFF + (PEB - DATA_OFF)]
                   for i in range(NLEB))
    assert vol[:4] == b'hsqs', 'squashfs magic not found where ubi_rootfs is expected'
    used = int.from_bytes(vol[40:48], 'little')
    sqsh_out.write_bytes(vol[:used])
    print('ubi_rootfs SquashFS carved from the attacker-built image: %d bytes -> %s' % (used, sqsh_out))


if __name__ == '__main__':
    main()
