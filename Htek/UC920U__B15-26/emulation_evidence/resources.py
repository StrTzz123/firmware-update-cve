import struct,re,subprocess
from pathlib import Path
d=Path('_work/920U/fw920U.rom').read_bytes()
declared={k.decode():int(v) for k,v in re.findall(rb'(\w+\.zip) size:(\d+)',d[1024:1226])}
folder=Path('_work/resources'); folder.mkdir(exist_ok=True)
with open('out/resources.txt','wb') as out:
    out.write(d[1024:1226])
    for i in range(0x20,0x110,30):
        a,b,n=struct.unpack_from('>II22s',d,i)
        name=n.rstrip(b'\0').decode()
        if name not in declared: continue
        assert declared[name] in [b*2,b*2-1]
        f=folder/name;f.write_bytes(d[2*a:2*a+declared[name]])
        out.flush()
        subprocess.run(['7z','l',str(f)],stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT)
