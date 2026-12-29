import json,os,stat
from pathlib import Path
from ubireader.ubifs import ubifs,walk
from ubireader.ubi_io import ubi_file
from ubireader.utils import guess_leb_size
meta={}
for part in ('root','slcore'):
    f='_work/'+part+'.ubifs'
    src=ubi_file(f,guess_leb_size(f),0,os.stat(f).st_size)
    fs=ubifs(src)
    nodes,errors={},[]
    walk.index(fs,fs.master_node.root_lnum,fs.master_node.root_offs,nodes,errors)
    assert not errors
    def visit(i,p):
        ino=nodes[i]['ino']
        st=p.lstat()
        assert stat.S_IFMT(ino.mode)==stat.S_IFMT(st.st_mode),p
        meta[str(p)]=[ino.mode,ino.uid,ino.gid,ino.mtime_sec]
        if not stat.S_ISLNK(ino.mode):
            # Never set suid bits or change ownership on the host.
            os.chmod(p,(ino.mode&0o755) | (0o700 if stat.S_ISDIR(ino.mode) else 0o400))
        for ent in nodes[i].get('dent',[]):
            assert ent.name not in ('.','..') and '/' not in ent.name
            visit(ent.inum,p/ent.name)
    visit(1,Path('_work',part))
    print(part,'LEB',guess_leb_size(f),'inodes',len(nodes),'bad blocks',errors)
Path('_work/meta.json').write_text(json.dumps(meta))
