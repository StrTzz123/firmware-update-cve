from ubireader.scripts import ubireader_extract_files as cli
from ubireader.ubifs import walk
import os, stat
from pathlib import Path
root=Path(os.environ["RF"]).resolve()
assert root.is_relative_to(Path(os.environ['WORK']).resolve())
def read_modes(fs, dest, *args):
    meta, bad = {}, []
    walk.index(fs,fs.master_node.root_lnum,fs.master_node.root_offs,meta,bad)
    assert not bad, bad
    count=[0,0]
    def visit(ino, p):
        info=meta[ino]
        mode=info["ino"].mode
        seen=p.lstat().st_mode
        assert stat.S_IFMT(mode)==stat.S_IFMT(seen), p
        if stat.S_ISLNK(seen): return
        assert p.resolve().is_relative_to(root)
        if stat.S_ISDIR(seen):
            for ent in info.get("dent",[]): visit(ent.inum,p/ent.name)
        p.chmod(mode&0o777)
        count[0]+=1
        count[1]+=int(stat.S_ISREG(mode) and bool(mode&0o111))
    visit(1, root)
    print("UBIFS modes restored (non-links, no set-ID or ownership changes):",count[0],"executable regular files:",count[1])
cli.extract_files=read_modes
cli.main()

