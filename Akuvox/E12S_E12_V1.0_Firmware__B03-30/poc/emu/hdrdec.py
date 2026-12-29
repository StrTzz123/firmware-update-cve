#!/usr/bin/env python3
"""Decode the obfuscated MORR header the way /app/bin/upgradetool does (VA 0x405024 + 0x4025B0).

  hdrdec.py <upgradetool> <rom>

Order (from the disassembly):
  raw[0x14],[0x24],[0x28] saved; 0x14<-raw[0x6C], 0x28<-raw[0x70], 0x24<-raw[0x74]
  deobf(buf=hdr+0x0C, len=0x5C, rot=hdr[0x7C]):  byte = SBOX[byte] for all, then rotate-left by rot % 0x5C
  results: 0x0C rom_type, 0x10 process_type, 0x18 device_id, 0x1C oem_id, 0x20 rom_version ptr,
           0x14 -> parked to 0x6C, 0x28 -> 0x70, 0x24 -> 0x74
"""
import struct, sys

tool, rompath = sys.argv[1], sys.argv[2]
tool_data = open(tool, 'rb').read()
# PT_LOAD#2: file 0x08b1ac -> VA 0x49b1ac ; SBOX VA 0x49bc40
SBOX = tool_data[0x8B1AC + (0x49BC40 - 0x49B1AC):][:256]
print('SBOX @VA 0x49bc40 (file 0x%x): first 16 = %s' % (0x8B1AC + (0x49BC40 - 0x49B1AC), SBOX[:16].hex(' ')))
print('SBOX is a permutation: %s ; SBOX[0xFA]=%02X SBOX[0x7C]=%02X' % (len(set(SBOX)) == 256, SBOX[0xFA], SBOX[0x7C]))
rom = open(rompath, 'rb').read()
hdr = bytearray(rom[:0x8C])
def wxor(buf):
    v = 0
    for w in struct.unpack('<%dI' % (len(buf) // 4), buf[:len(buf) // 4 * 4]):
        v ^= w
    return v
rom_size = struct.unpack_from('<I', hdr, 0x24)[0]
print('raw hdr_sum  @0x08 = %08X ; XOR of LE words hdr[0x0C:0x8C] = %08X -> %s' % (
    struct.unpack_from('<I', hdr, 8)[0], wxor(hdr[0x0C:0x8C]), 'MATCH' if struct.unpack_from('<I', hdr, 8)[0] == wxor(hdr[0x0C:0x8C]) else 'MISMATCH'))
print('raw body_sum @0x28 = %08X ; XOR of LE words rom[0x8C:0x8C+rom_size] = %08X -> %s' % (
    struct.unpack_from('<I', hdr, 0x28)[0], wxor(rom[0x8C:0x8C + rom_size]), 'MATCH' if struct.unpack_from('<I', hdr, 0x28)[0] == wxor(rom[0x8C:0x8C + rom_size]) else 'MISMATCH'))

# emulate the field moves
work = bytearray(hdr)
work[0x14:0x18], work[0x28:0x2C], work[0x24:0x28] = hdr[0x6C:0x70], hdr[0x70:0x74], hdr[0x74:0x78]
buf = bytearray(SBOX[b] for b in work[0x0C:0x68])
rot = hdr[0x7C] % 0x5C
buf = buf[rot:] + buf[:rot]
dec = hdr[:]
dec[0x0C:0x68] = buf
print('rotation: hdr[0x7C]=%d, %d %% 0x5C = %d' % (hdr[0x7C], hdr[0x7C], rot))
print('decoded header:')
for off in range(0, 0x8C, 16):
    print('  %03X: %s' % (off, ' '.join('%02X' % b for b in dec[off:off + 16])))
w = lambda o: struct.unpack_from('<I', dec, o)[0]
print('rom_type     [0x0C] = %#x' % w(0x0C))
print('process_type [0x10] = %#x' % w(0x10))
print('partition_num[0x14] = %d (raw, plain)' % struct.unpack_from('<I', hdr, 0x14)[0])
print('device_id    [0x18] = %d' % w(0x18))
print('oem_id       [0x1C] = %#x' % w(0x1C))
print('rom_version ptr[0x20] = %#x -> bytes at rom[%#x:]: %r' % (w(0x20), w(0x20), rom[w(0x20):w(0x20) + 24]))
print('rom_size     [0x24] = %#x (%d)' % (w(0x24), w(0x24)))
print('body_sum     [0x28] = %#x' % w(0x28))
for o in range(0x2C, 0x68, 4):
    print('  [%02X] = %#010x  %r' % (o, w(o), bytes(dec[o:o + 4])))
print('  [0x6C] = %#010x (from parked 0x6C)' % w(0x6C))
print('  [0x70] = %#010x (from parked 0x70)' % w(0x70))
print('  [0x74] = %#010x (from parked 0x74)' % w(0x74))
print('  [0x78] = %#010x  [0x7C] rot=%d  [0x80:0x8C] = %s' % (struct.unpack_from('<I', hdr, 0x78)[0], hdr[0x7C], hdr[0x80:0x8C].hex(' ')))
print('tail 0x80..0x8C via SBOX: %r' % bytes(SBOX[b] for b in hdr[0x80:0x8C]))
