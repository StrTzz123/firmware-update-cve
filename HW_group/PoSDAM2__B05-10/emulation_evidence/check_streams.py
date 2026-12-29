"""Identify standard Linux firmware markers and test common compressed streams.
Only reads the supplied sample. Do not infer the image format from short coincidences.
"""
import pathlib, zlib, lzma, sys
data = pathlib.Path(sys.argv[1]).read_bytes()
headers = {'ELF':b'\x7fELF','uImage':bytes.fromhex('27051956'),'FIT/FDT':bytes.fromhex('d00dfeed'),
    'ARM zImage':bytes.fromhex('18286f01'),'AArch64 Image':b'ARM\x64','SquashFS':b'hsqs',
    'SquashFS-BE':b'sqsh','SquashFS-LZMA':b'shsq','SquashFS-LZMA-BE':b'qshs',
    'CramFS':bytes.fromhex('453dcd28'),'CramFS-BE':bytes.fromhex('28cd3d45'),
    'CPIO/newc':b'070701','CPIO/crc':b'070702','CPIO/odc':b'070707','UBI':b'UBI#',
    'UBIFS':bytes.fromhex('31181006'),'ROMFS':b'-rom1fs-', 'gzip':bytes.fromhex('1f8b08'), 'xz':b'\xfd7zXZ\x00',
    'Zstd':bytes.fromhex('28b52ffd'),'LZ4':bytes.fromhex('04224d18'),'bzip2':b'BZh','ZIP':b'PK\x03\x04',
    '7z':bytes.fromhex('377abcaf271c'),'tar':b'ustar','TRX':b'HDR0','U-Boot':b'U-Boot','Linux':b'Linux',
    'BusyBox':b'BusyBox','init':b'/sbin/init','httpd':b'httpd','HTML':b'<html'}
print('Size:', len(data))
for name,h in headers.items():
    print('%-20s %d%s' % (name, data.count(h), (' first offset 0x%x' % data.index(h)) if h in data else ''))
print('Checking for DEFLATE, zlib and common raw LZMA1 streams (at least 4096 bytes of output)')
def check(name, s, decoder, off):
    try:
        out=decoder.decompress(s, 1<<20)
    except (zlib.error, lzma.LZMAError):
        return 0
    if len(out) >= 4096:
        print(name,'offset',hex(off),'bytes out',len(out),'eof',decoder.eof,'start',out[:16].hex())
        return 1
    return 0
counts = {'DEFLATE':0,'zlib':0,'LZMA1':0}
for i, b in enumerate(data):
    if b & 6 in (2,4):
        counts['DEFLATE'] += check('DEFLATE',data[i:i+8192],zlib.decompressobj(-15),i)
    if b & 15 == 8 and b<128 and i+1<len(data) and (b*256+data[i+1])%31==0:
        counts['zlib'] += check('zlib',data[i:i+8192],zlib.decompressobj(),i)
    if b==0:
        for lc,pb in [(3,2),(2,2),(0,0),(3,0),(4,2)]:
            decoder=lzma.LZMADecompressor(format=lzma.FORMAT_RAW,filters=[dict(id=lzma.FILTER_LZMA1,dict_size=1<<20,lc=lc,lp=0,pb=pb)])
            counts['LZMA1'] += check('LZMA1',data[i:i+8192],decoder,i)
print('Candidate count:',counts)
