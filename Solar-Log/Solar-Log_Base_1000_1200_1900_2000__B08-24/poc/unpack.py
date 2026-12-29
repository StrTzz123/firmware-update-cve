#!/usr/bin/env python3
"""B08-24 Solar-Log Base firmware container parser / unpacker (stdlib only).

Container layout (verified against
firmware_base_6.4.3_178_20261103.bin, sha256 59d4d7cc...b9c6):

    gzip member  ->  repeated records:
                        u8              name length (n)
                        n bytes         record name, NUL padded (e.g. "b:/temp/root.ubifs")
                        u32 LE          payload size
                        payload         bytes, every record obfuscated with the single-byte XOR 0xd3
    1850 bytes    ->  data after the gzip member: "SL" header + PEM public key + 1024-byte
                      binary blob (signature; not interpreted here, saved as trailing.bin)

Usage:  python3 -I unpack.py <firmware.bin> <outdir>
Writes <outdir>/records.json and every record payload under <outdir>/records/.
"""
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

XOR_KEY = 0xD3
TABLE = bytes(i ^ XOR_KEY for i in range(256))


def main() -> None:
    fw = Path(sys.argv[1])
    out = Path(sys.argv[2])
    (out / "records").mkdir(parents=True, exist_ok=True)
    raw = fw.read_bytes()
    print("file", fw.name, "bytes", len(raw), "sha256", hashlib.sha256(raw).hexdigest())

    d = zlib.decompressobj(31)
    a = d.decompress(raw)
    assert d.eof, "gzip member not terminated"
    print("gzip member uncompressed bytes", len(a), "trailing bytes", len(d.unused_data))
    trailing = d.unused_data
    (out / "trailing.bin").write_bytes(trailing)

    records = []
    pos = 0
    while pos < len(a):
        n = a[pos]
        name = a[pos + 1 : pos + 1 + n].rstrip(b"\0").decode("ascii")
        pos += n + 1
        size = struct.unpack_from("<I", a, pos)[0]
        pos += 4
        payload = a[pos : pos + size]
        assert len(payload) == size, "truncated record"
        data = payload.translate(TABLE)
        if name.endswith(".ubifs"):
            assert data.startswith(b"\x31\x18\x10\x06"), "UBIFS magic missing"
        rec = {
            "name": name,
            "offset": pos,
            "size": size,
            "xor_d3": True,
            "magic": data[:4].hex(),
            "sha256_decoded": hashlib.sha256(data).hexdigest(),
        }
        (out / "records" / name.split("/")[-1]).write_bytes(data)
        records.append(rec)
        print(f"{name:24s} offset={pos:9d} bytes={size:9d} xor_d3=yes "
              f"head={data[:4].hex()} sha256={rec['sha256_decoded'][:16]}...")
        if size < 64:
            print("    decoded:", data)
        pos += size
    print("records end at", pos, "of", len(a))
    (out / "records.json").write_text(json.dumps(records, indent=1) + "\n")


if __name__ == "__main__":
    main()
