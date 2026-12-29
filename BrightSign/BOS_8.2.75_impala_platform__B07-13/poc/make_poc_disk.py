#!/usr/bin/env python3
"""B07-13 PoC material: build the update packages used in the emulation from the original vendor
release, with the Python standard library only.

  python3 make_poc_disk.py <vendor impala-8.2.75-update.bsfw> <out_dir> [--disk]

Writes:
  <out_dir>/poc_stripped.bsfw   the vendor release truncated right before the `sig_1` member header
                                (first 136,888,590 bytes: every other member, hash_sha256 and
                                hash_sha256v included, is byte-identical to the release)
  <out_dir>/poc_disk.img        (--disk) raw image: [poc_stripped.bsfw | 4096-byte pad | original release]
                                attached to the VM as a read-only virtio-blk disk

A .bsfw is a Unix `ar` archive. check-for-update collects the members named `sig_*`; when there are
none, the signature loop is replaced by the "Secure-keys" test (0x25ff0 `begin == end -> 0x260da`).
Removing the two trailing signature members is therefore enough to reach that test.

The script also re-derives the release's manifest digest:
  hash_sha256 member == SHA-256(data of every member except hash_* / sig_*, in archive order)
"""
import hashlib, os, sys

MEMBERS = [  # name, size - as shipped in impala-8.2.75-update.bsfw (sha256 f72cce53...4777)
    ("applyfw.sh", 5881), ("checks_im.sh", 214), ("writefw_im.sh", 9276), ("fwup_fs_im", 5770480),
    ("p_im_bolt", 1032704), ("p_im_bolt1", 262144), ("p_im_kernel", 5086492), ("p_im_rescue", 7492748),
    ("v_im_rootfs", 117059584), ("f_im_eac3", 167936), ("info_format", 2), ("info_machine", 7),
    ("info_vendor", 11), ("info_version", 7), ("hash_sha256", 65), ("hash_sha256v", 65),
    ("sig_1", 256), ("sig_1v", 256),
]


def layout():
    """(offset of the member data, data length) for each member of the vendor archive."""
    out, off = {}, 8
    for name, size in MEMBERS:
        out[name] = (off + 60, size)
        off += 60 + size + (size % 2)
    return out, off


def main():
    src, out_dir = sys.argv[1], sys.argv[2]
    want_disk = "--disk" in sys.argv[3:]
    os.makedirs(out_dir, exist_ok=True)
    lay, total = layout()
    stripped_len = lay["sig_1"][0] - 60            # start of the `sig_1` header
    with open(src, "rb") as f:
        blob = f.read(total)
    assert len(blob) == total == 136889222, (len(blob), total)
    assert blob[:8] == b"!<arch>\n"
    for name, (off, size) in lay.items():           # every member header is where we expect it
        assert blob[off - 60:off - 60 + len(name) + 1] == (name + "/").encode(), name

    h = hashlib.sha256()
    for name, (off, size) in lay.items():
        if not name.startswith(("hash_", "sig_")):
            h.update(blob[off:off + size])
    member = blob[lay["hash_sha256"][0]:lay["hash_sha256"][0] + 65].decode().strip()
    print("manifest  SHA-256(payload members) =", h.hexdigest(), "| hash_sha256 member =", member,
          "MATCH" if h.hexdigest() == member else "MISMATCH")

    stripped = blob[:stripped_len]
    assert stripped.endswith(blob[lay["hash_sha256v"][0]:lay["hash_sha256v"][0] + 66])
    p = os.path.join(out_dir, "poc_stripped.bsfw")
    open(p, "wb").write(stripped)
    print("wrote %s: %d bytes, sha256 %s" % (p, len(stripped), hashlib.sha256(stripped).hexdigest()))
    print("  members removed:", [n for n in lay if n.startswith("sig_")],
          "| members kept:", len(lay) - 2)
    if want_disk:
        pad = (-len(stripped)) % 4096
        img = stripped + b"\0" * pad + blob
        img += b"\0" * ((-len(img)) % 512)
        d = os.path.join(out_dir, "poc_disk.img")
        open(d, "wb").write(img)
        print("wrote %s: %d bytes (original release at byte offset %d)" % (d, len(img), len(stripped) + pad))


if __name__ == "__main__":
    main()
