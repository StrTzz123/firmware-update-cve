"""Decode the Silex ".VUP" container of AP-703W6 E model 2.2.0 into its raw flash extents.

Container (reverse engineered; see README "Vulnerability Details"):
  0x00  ".VUP"                     magic
  0x08  model string                "SX-ND-7350W6"
  0x16  version string              "2.2.02"
  0x3B  BE32 payload length, 0x3F BE32 strip count (63906 incl. strip 0)
  0x43  strips: [BE16 type=3][BE16 seq][BE32 flash addr][BE16 len][len bytes data][BE16 sum16]
        data is XOR-obfuscated with a fixed 8-byte table indexed by (seq-1) % 8;
        sum16 = sum(data) & 0xffff over the obfuscated bytes.
  last:  seq=0xffff, addr=len=0 (terminator).
Derived from the Codex emulation pass script (report_dir/emulation_evidence/unpack_vup.py),
with an output-directory argument added.
"""
from pathlib import Path
import struct, sys

src, outdir = Path(sys.argv[1]), Path(sys.argv[2])
outdir.mkdir(parents=True, exist_ok=True)
data = src.read_bytes()
assert data[:4] == b'.VUP' and int.from_bytes(data[0x3b:0x3f], 'big') + 0x45 == len(data)
fills = bytes.fromhex('c3 f3 bc 8a cc e5 d7 9f')
tables = [bytes(v ^ fill for v in range(256)) for fill in fills]
p, number, expected = 0x4f, 1, None
vols = {}
while p < len(data):
    op, seq, address, size = struct.unpack_from('>HHIH', data, p)
    assert op == 3
    if seq == 0xffff:
        assert address == size == 0 and p + 14 == len(data)
        break
    assert seq == number and 0 < size <= 480
    payload = data[p + 10:p + 10 + size]
    assert sum(payload) % 65536 == struct.unpack_from('>H', data, p + 10 + size)[0], seq
    if address != expected:
        vol = bytearray()
        vols[address] = vol
        print(f'record={seq} file_offset=0x{p:x} address=0x{address:x}')
    vol.extend(payload.translate(tables[(seq - 1) % 8]))
    p += 12 + size
    expected = address + size
    number += 1
assert number == 63906 and seq == 65535
print('validated', number - 1, 'records (sequence, size and sum16)')
for start, vol in vols.items():
    out = outdir / f'part-{start:08x}.bin'
    out.write_bytes(vol)
    print(out, len(vol), vol[:16].hex())
