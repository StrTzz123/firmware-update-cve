from pathlib import Path
from struct import unpack_from
from zlib import crc32
import hashlib
for p in sorted(Path('_work/parts').glob('*.img')):
    d=p.read_bytes()
    size=unpack_from('>I',d,12)[0]
    csize=unpack_from('<I',d,68)[0]
    body=d[64:64+size]
    check=crc32(body)==unpack_from('>I',d,24)[0]
    pad=body[csize:]
    print(p.name,'uImage payload bytes',size,'CRC32 matches header',check,'CramFS bytes',csize,'trailing bytes',len(pad),'unique tail byte values',len(set(pad)),'SHA256',hashlib.sha256(d).hexdigest())
    assert check and len(body)==size and 0<csize<=size
