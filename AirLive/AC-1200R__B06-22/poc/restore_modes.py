from pathlib import Path
import os, re, stat
root = Path("_work/rootfs")
items = re.findall(r"^Path = (.+)\nFolder = [+-]\n(?:[^\n]*\n){3}Mode = (.{10})$", (Path(os.getenv("B06_RESULTS","out"))/"modes.txt").read_text(),re.M)
assert len(items) == 533, len(items)
for name, mode in items:
    p = root/name
    assert not name.startswith("/") and ".." not in Path(name).parts
    assert p.parent.resolve().is_relative_to(root.resolve())
    if mode[0] == 'l':
        if not p.is_symlink():
            target = p.read_text()
            p.unlink()
            p.symlink_to(target)
    elif mode[0] in '-d':
        assert not p.is_symlink()
        bits = sum(1 << (8-i) for i, c in enumerate(mode[1:]) if c != '-')
        p.chmod(bits)
        assert stat.filemode(p.stat().st_mode) == mode
    else:
        assert name == 'dev/console' and mode[0]=='c'
        p.unlink(missing_ok=True) # add 5,1 to the newc archive, never mknod on host
root.chmod(0o755)
print(f'{len(items)} archive entries including {sum(m[0]=="l" for _,m in items)} symlinks. dev/console reserved for guest.')
