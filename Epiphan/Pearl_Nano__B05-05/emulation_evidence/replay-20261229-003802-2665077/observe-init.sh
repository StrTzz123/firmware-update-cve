#!/usr/bin/env bash
set -eu
mkdir -p _work/overlay
cpio --quiet -i --to-stdout init < _work/builtin.cpio > _work/original-init
# Insert the observer only in the volatile upper layer before BusyBox reads inittab.
python - <<'PY'
from pathlib import Path
src=Path('_work/original-init').read_text()
marker='    echo "Switching from boot root file system to the real thing"'
assert src.count(marker)==1
extra='''    cat /b05-observe.sh > "$ROOT/b05-observe.sh"
    while IFS= read -r line; do
        echo "$line"
        if [ "$line" = "::sysinit:/etc/rc.sysinit" ]; then echo "::sysinit:/bin/sh /b05-observe.sh"; fi
    done < "$ROOT/etc/inittab" > "$ROOT/etc/inittab.b05"
    mv "$ROOT/etc/inittab.b05" "$ROOT/etc/inittab"
'''
Path('_work/overlay/init').write_text(src.replace(marker,extra+marker))
PY
diff -u --label original/init --label instrumented/init _work/original-init _work/overlay/init >out/init.diff || test $? = 1
cp out/observe.sh _work/overlay/b05-observe.sh
chmod 755 _work/overlay/{init,b05-observe.sh}
(cd _work/overlay && printf 'init\nb05-observe.sh\n' | cpio --quiet -o -H newc --owner=0:0) >_work/observe.cpio
