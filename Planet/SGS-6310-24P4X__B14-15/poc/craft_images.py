#!/usr/bin/env python3
"""Build test images for emu_fw_check.py from the vendor .bin (BDCO container).

The trailing 64 bytes of a BDCO .bin are the lowercase-hex SHA-256 of every byte
before them. "Re-signing" therefore only means recomputing that self-carried digest.

Usage: craft_images.py <vendor.bin> <out_dir>
"""
import hashlib
import struct
import sys
from pathlib import Path

NEEDLE = b"2928E_MIPS34KC"


def digest(data: bytes) -> bytes:
    return hashlib.sha256(data[:-64]).hexdigest().encode()


def resign(data: bytes) -> bytes:
    return data[:-64] + digest(data)


def patch_once(data: bytes, old: bytes, new: bytes, start: int = 0, end: int | None = None) -> bytes:
    """Same-length replacement of the single occurrence of `old` inside data[start:end]."""
    assert len(old) == len(new), "same-length replacement keeps every TLV offset valid"
    region = data[start:end]
    assert region.count(old) == 1, (old, region.count(old))
    return data[:start] + region.replace(old, new) + (data[end:] if end is not None else b"")


def tlv_offset(data: bytes, key: int) -> int:
    start = struct.unpack_from(">I", data, 0x10)[0] + struct.unpack_from(">I", data, 0x14)[0]
    pos = start
    while pos + 8 <= len(data) - 64:
        k, ln = struct.unpack_from(">II", data, pos)
        if ln < 8:
            break
        if k == key:
            return pos
        pos += ln
    raise KeyError(key)


def main():
    src, out = Path(sys.argv[1]), Path(sys.argv[2])
    out.mkdir(parents=True, exist_ok=True)
    vendor = src.read_bytes()
    assert vendor[:4] == b"BDCO" and vendor[-64:] == digest(vendor), "vendor image digest mismatch"
    o_aux, o_cfg = tlv_offset(vendor, 0xA), tlv_offset(vendor, 0xD)
    print(f"vendor: {len(vendor)} bytes, TLV 0xA @{o_aux:#x}, TLV 0xD @{o_cfg:#x}, "
          f"trailing digest {vendor[-64:].decode()}")

    # Same-length edit of the default configuration that ships inside the image:
    # the factory admin password becomes an attacker-chosen one.
    tampered = patch_once(vendor, b"username admin password 0 admin",
                          b"username admin password 0 Pwn3d", start=o_cfg)
    assert len(tampered) == len(vendor)

    cases = {
        "vendor_original.bin": vendor,
        "tampered_norehash.bin": tampered,                       # edited, old digest left in place
        "tampered_resigned.bin": resign(tampered),               # edited + digest recomputed by "attacker"
        "bad_magic_resigned.bin": resign(patch_once(vendor, b"BDCO", b"BDCX")),
        "no_aux_resigned.bin": resign(vendor[:o_aux] + struct.pack(">I", 9) + vendor[o_aux + 4:]),
        "wrong_model_resigned.bin": resign(vendor[:o_aux] + vendor[o_aux:].replace(NEEDLE, b"2928E_MIPS34KD")),
        "garbage_digest.bin": vendor[:-64] + b"0" * 64,          # correct length, not the real digest
        "short.bin": vendor[:0x1FFFFF],
    }
    for name, blob in cases.items():
        (out / name).write_bytes(blob)
        print(f"{name:26s} {len(blob):8d} bytes sha256={hashlib.sha256(blob).hexdigest()[:16]}... "
              f"diff_bytes_vs_vendor={sum(a != b for a, b in zip(blob, vendor))}")


if __name__ == "__main__":
    main()
