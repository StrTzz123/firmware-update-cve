from pathlib import Path
import lzma,re,struct,zlib
fw=Path('_work/Airlive_AC1200R_1.17_upg.bin').read_bytes()
header=fw[20:84]
size=struct.unpack('>I',header[12:16])[0]
print("uImage CRC for payload:", hex(zlib.crc32(fw[84:84+size])), "expected:", hex(struct.unpack('>I',header[24:28])[0]))
d=lzma.LZMADecompressor(format=lzma.FORMAT_ALONE)
k=d.decompress(fw[84:0x110000], max_length=4*1024*1024)
print("LZMA kernel size:",len(k))
for p in (rb'Linux version [^\0\r\n]{1,270}',rb'[^\0\r\n]{0,20}(?:Ralink|MediaTek|MT7620|MT7621|RT6855|RT3883|RT2880)[^\0\r\n]{0,60}'):
    for s in list(dict.fromkeys(re.findall(p,k)))[:12]:
        print(s.decode("ascii","replace").strip())
