"""Make a disposable MBR SD card using only unprivileged file operations."""
from pathlib import Path
import shutil,struct,subprocess
w=Path('_work')
boot=w/'boot'
boot.mkdir(exist_ok=True)
for name in ['BOOT.BIN','image.ub','VERSIONS','uEnv.txt','md5sum','up2date.pre']:
    shutil.copyfile(w/'pkg'/name,boot/name)
b=w/'p1.ext4'
M=1<<20
with b.open('wb') as f: f.truncate(96*M)
subprocess.run(['mkfs.ext4','-q','-F','-L','EPIPHAN_BOOT','-O','^orphan_file,^metadata_csum_seed','-d',boot,b],check=True)
mbr=bytearray(512)
mbr[510:]=b'\x55\xaa'
with (w/'sd.img').open('wb') as disk:
    disk.truncate(512*M)
    for i,(start,size,src) in enumerate([(4,96,b),(100,412,w/'pkg/rootfs.sfs')]):
        assert src.stat().st_size<=size*M
        struct.pack_into('<B3sB3sII',mbr,446+i*16,0,b'\xfe\xff\xff',0x83,b'\xfe\xff\xff',start*2048,size*2048)
        disk.seek(start*M)
        with src.open('rb') as f: shutil.copyfileobj(f,disk)
        print(f'mmcblk0p{i+1} {start=} MiB {size=} MiB {src}')
    disk.seek(0)
    disk.write(mbr)
