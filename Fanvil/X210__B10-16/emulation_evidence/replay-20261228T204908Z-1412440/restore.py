"""Restore UBIFS execution bits without privileged mknod/chown on the host."""
import os, stat, json, sys
from pathlib import Path
from ubireader.ubifs import output
from ubireader.scripts import ubireader_extract_files as cli
root = Path(sys.argv[1]).resolve()
devices = {}
def setperms(path, inode):
    path=Path(path)
    if path.is_symlink(): return
    assert path.resolve().is_relative_to(root)
    if path.is_dir():
        os.chmod(path, inode['ino'].mode & 0o777 | 0o700)
    else:
        os.chmod(path, inode['ino'].mode & 0o777 | 0o600)
def record(path,mode,dev):
    name=Path(path).resolve().relative_to(root)
    devices[str(name)]=[oct(mode),os.major(dev),os.minor(dev)]
    Path(path).touch(exist_ok=False)
output._set_file_perms=setperms
os.mknod=record
sys.argv=['ubireader_extract_files','-k','-o','_work/vol','_work/root.ubi']
cli.main()
for path in devices:
    (root/path).unlink()
print('Device metadata, no host nodes:', devices)
Path('out/devices.json').write_text(json.dumps(devices,indent=2)+'\n')
