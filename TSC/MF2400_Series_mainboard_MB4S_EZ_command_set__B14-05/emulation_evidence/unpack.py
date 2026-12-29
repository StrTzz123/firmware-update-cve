"""Decode the TS01 stream from the MB4S update. Run in B14-05."""
import pathlib, struct, hashlib
base = pathlib.Path('_work/unpacked')
b = (base / 'MB4S_VA2.12A.1_EZD.NEW').read_bytes()
print('outer header:', b[:36])
assert b[:8] == b'FuseMB4S' and len(b) == 36+int(b[18:26],16)
inner, size, tag = struct.unpack_from('<II4s', b, 36)
print('inner words %08x %08x %r' % (inner, size, tag))
assert tag == b'TS01' and size <= len(b)-44 and not any(b[44+size:])
data = b[48:44+size]
print('compressed [0x30, %#x), %d bytes, padding %d' % (44+size,len(data),len(b)-44-size))
print('additive sums (outer content, tag + stream): %08x %08x' % (sum(b[36:]), sum(b[44:44+size])))
assert sum(b[36:]) == int(b[27:35],16) and sum(b[44:44+size]) == inner
# 4 KiB LZSS ring, 8 LSB-first flags, match length 3..18.
ring = bytearray(b' ' * 4078 + b'\0' * 18)
pos = 4078
out = bytearray()
i = 0
init_refs = 0
while i < len(data)-1:
    flags = data[i]
    i += 1
    for bit in range(8):
        if i == len(data):
            break
        if flags & (1 << bit):
            val = data[i]
            i += 1
            ring[pos] = val
            pos = (pos+1) % 4096
            out.append(val)
        else:
            if len(data) - i == 1:
                print("incomplete final match at offset %#x, unused byte %02x" % (i + 48, data[i]))
                break
            lo, hi = data[i:i+2]
            i += 2
            src = lo + ((hi & 0xf0) << 4)
            for k in range((hi & 15)+3):
                j = (src+k) % 4096
                if (j-4078) % 4096 >= len(out):
                    init_refs += 1
                val = ring[j]
                ring[pos] = val
                pos = (pos+1) % 4096
                out.append(val)
        assert len(out) <= 32*1024**2
print('consumed %d bytes, decoded %d (%#x), initial ring reads = %d' % (i,len(out),len(out),init_refs))
print('sha256:', hashlib.sha256(out).hexdigest())
print('first 16 LE words:', ' '.join('%08x' % w for w in struct.unpack_from('<16I', out)))
assert len(data)-i==1 and data[i:]==bytes([0xd1])
assert hashlib.sha256(out).hexdigest()=='418173e0cd3fd63d2db8610806f5312564cb102c1e6a51a710e668188fbd82aa'
(base/'MB4S.bin').write_bytes(out)
