import struct, pathlib, zlib
work = pathlib.Path('_work')
img=(work/'MSFImage_78.9.0.19-r9').read_bytes()
for i,k in enumerate(['bld','ker','fs','cmd','jpg','bld2']):
    at,n,ver,_,_,date,name=struct.unpack_from('<6I16s',img,80*i)
    assert name.rstrip(b'\x00').decode()==k and at+n<=len(img)
    print('%-5s offset=%#010x length=%#010x version=%08x date=%08x'%(k,at,n,ver,date))
    blob=img[at:at+n]
    (work/k).write_bytes(blob)
    if k=='fs':
        gz=zlib.decompressobj(31)
        raw=gz.decompress(blob)
        assert gz.eof
        print('gzip output length',len(raw),'unused bytes',len(gz.unused_data),'first bytes',raw[:32])
        (work/'fs.raw').write_bytes(raw)
