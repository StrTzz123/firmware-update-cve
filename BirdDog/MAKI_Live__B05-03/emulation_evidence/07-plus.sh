set -eu
. "$HOME/lab_runs/B05-03/out/env.sh"
mkdir -p _work/extra/parameter0 _work/extra/app/shell
printf '%s\n' 52:54:00:05:03:01 >_work/extra/parameter0/MACAddress
cp out/static.conf _work/extra/qemu/
# Record appmain's exit through a waiting guest shell. No binary edits.
"$PY" - <<'PY'
import gzip
from pathlib import Path
r=Path('_work/rootfs')
e=Path('_work/extra')
p=Path('app/shell/start.sh')
a=(r/p).read_bytes()
b=a.replace(b'/app/service/appmain >/dev/console &',b'( /app/service/appmain >/dev/console; echo "=== appmain exit $? ===" >/dev/console ) &')
assert a!=b
(e/p).write_bytes(b)
(e/p).chmod(0o755)
with open('out/expanded-assets.txt','w') as f:
    for z in sorted((r/'app/web/www/htdocs').rglob('*.gz')):
        rel=z.relative_to(r).with_suffix('')
        if (r/rel).exists(): continue
        dest=e/rel
        dest.parent.mkdir(parents=True,exist_ok=True)
        dest.write_bytes(gzip.decompress(z.read_bytes()))
        print(rel,dest.stat().st_size,file=f)
PY
diff -u _work/{rootfs,extra}/app/shell/start.sh >out/start.diff || test $? -eq 1
bash out/05-pack.sh plus
