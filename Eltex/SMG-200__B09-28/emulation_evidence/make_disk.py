"""Build a sparse DOS disk for the guest's four eMMC mountpoints."""
from pathlib import Path
import struct, subprocess
p = Path('emmc.raw')
sizes = [64, 512, 512, 512]
sources = [None, 'payload/fs', 'payload/fs_upd', None]
start = 2048
mbr = bytearray(512)
mbr[-2:] = b'\x55\xaa'
with p.open("wb") as f:
    f.truncate((1+sum(sizes))*1024**2)
    for k, size in enumerate(sizes):
        n = size * 2048
        struct.pack_into('<B3sB3sII', mbr,446+k*16,0,b'\xfe\xff\xff',0x83,b'\xfe\xff\xff',start,n)
        start += n
    f.write(mbr)
offset = 1024**2
for k,(size,source) in enumerate(zip(sizes,sources),1):
    cmd = ['mkfs.ext4','-q','-F','-m','0','-b','4096','-L','B09p%d'%k,
           '-O','^orphan_file,^metadata_csum_seed,^64bit','-E','nodiscard,offset=%d'%offset]
    if source: cmd.extend(['-d',source])
    cmd += [str(p),str(size*256)]
    print(cmd,flush=True)
    subprocess.run(cmd,check=True)
    offset += size*1024**2
subprocess.run(['file',str(p)],check=True)
