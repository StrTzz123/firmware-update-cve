from pathlib import Path
import gzip, struct, os, shutil, io
base=Path(os.environ["W"])
s=Path('sample.fw').read_bytes()
o=0
while o+8<=len(s):
    t,l=struct.unpack_from('>II',s,o)
    o+=8
    assert o+l<=len(s)
    data=s[o:o+l]
    print(f"tag={t:#010x} payload_offset={o} size={l}", repr(data) if l<=16 else "")
    if data.startswith(b'\x1f\x8b\x08'):
        dst=base/f"payload-{t:x}"
        with gzip.GzipFile(fileobj=io.BytesIO(data)) as src, dst.open('wb') as out:
            shutil.copyfileobj(src, out)
        print(dst.name,dst.stat().st_size)
    o+=l
assert o==len(s)
