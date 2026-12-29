"""Keep original metadata for cpio. Only set ordinary rwx bits on the extracted copy."""
from pathlib import Path
from ubireader.ubifs import ubifs, walk
from ubireader.ubi_io import ubi_file
import stat,json,os
fs=ubifs(ubi_file('_work/root.ubifs',126976,0,None))
ino={}; bad=[]
walk.index(fs,fs.master_node.root_lnum,fs.master_node.root_offs,ino,bad)
assert not bad,bad
root=Path('_work/rootfs')
meta={}
def visit(n,path):
    obj=ino[n]['ino']
    st=path.lstat()
    assert stat.S_IFMT(st.st_mode)==stat.S_IFMT(obj.mode),path
    meta[str(path.relative_to(root))]=[obj.mode,obj.uid,obj.gid]
    if not stat.S_ISLNK(obj.mode):
        path.chmod((obj.mode & 0o777) | (0o700 if stat.S_ISDIR(obj.mode) else 0o400))
    for d in ino[n].get('dent',[]):
        assert '/' not in d.name and d.name not in ('.','..')
        visit(d.inum,path/d.name)
visit(1,root)
print('Checked UBIFS entries incl. root:',len(meta),'bad blocks:',bad)
Path('_work/meta.json').write_text(json.dumps(meta))
