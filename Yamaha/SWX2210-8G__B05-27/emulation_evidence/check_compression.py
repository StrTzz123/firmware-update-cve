#!/usr/bin/env python3
"""Read-only compression checks. Only report complete streams. No files written."""
import lzma, zlib, time
from pathlib import Path
from math import log2
from collections import Counter
b = Path("sample.fw").read_bytes()
buf = memoryview(b)
print("First 16 KiB and low-entropy blocks (1024 bytes)")
for pos in range(0, len(b), 1024):
    chunk = b[pos:pos+1024]
    h = -sum((n/len(chunk))*log2(n/len(chunk)) for n in Counter(chunk).values())
    if pos < 16384 or h < 7.3:
        print(f"{pos:#x}  {h:.4f} bits/byte")
for header,fmt in [(b'\x1f\x8b\x08',31),(b'\xfd7zXZ\x00','xz'),(b'BZh', 'bz2')]:
    offset = b.find(header)
    while offset>=0:
        print(f"{header!r} at {offset:#x}")
        try:
            if fmt == 'xz': obj=lzma.LZMADecompressor(memlimit=134217728)
            elif fmt=='bz2':
                import bz2
                obj=bz2.BZ2Decompressor()
            else: obj=zlib.decompressobj(fmt)
            payload=obj.decompress(buf[offset:], 33554432)
            print("eof",obj.eof, "bytes", len(payload), "prefix",payload[:12].hex())
        except (zlib.error, lzma.LZMAError, OSError) as e:
            print(str(e))
        offset=b.find(header,offset+1)
# Look for common LZMA-alone dictionaries and complete zlib streams.
sizes = {i << k for i in (2,3) for k in range(11,26)}
count=hits=0
for i in range(len(b)-13):
    if b[i+1] or b[i+2]&15 or b[i]>224 or int.from_bytes(buf[i+1:i+5],'little') not in sizes:
        continue
    count+=1
    try:
        obj=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE,memlimit=134217728)
        payload=obj.decompress(buf[i:],33554432)
        if obj.eof or len(payload)>65536:
            print("LZMA",hex(i),len(payload),obj.eof,payload[:16].hex())
            hits+=1
    except lzma.LZMAError: pass
print(f'LZMA-alone candidates={count}, decodable={hits}',flush=True)
count=hits=0
for i in range(len(b)-6):
    c=b[i]
    if c&15!=8 or c>120 or ((c<<8)+b[i+1])%31: continue
    count+=1
    try:
        obj=zlib.decompressobj()
        payload=obj.decompress(buf[i:],33554432)
        if obj.eof or len(payload)>65536:
            print("zlib",hex(i),len(payload),obj.eof,payload[:16].hex())
            hits+=1
    except zlib.error: pass
print(f'zlib candidates={count}, decodable={hits}',flush=True)
# Raw DEFLATE has no magic number. Discard short coincidences in arbitrary data.
hits=0
for i in range(len(b)-4):
    if b[i]&6==6: continue
    try:
        obj=zlib.decompressobj(-15)
        payload=obj.decompress(buf[i:i+65536],131072)
        if len(payload)>=4096:
            if hits<10: print("raw DEFLATE",hex(i),len(payload),obj.eof,payload[:16].hex())
            hits+=1
    except zlib.error: pass
print(f'raw DEFLATE offsets producing >=4096 bytes from <=64 KiB input: {hits}')
