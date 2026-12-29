# Read-only unpack of the vendor zip + fat-jar with path-safe extraction (python stdlib only).
import sys, zipfile, os, hashlib
src, out = sys.argv[1], sys.argv[2]
def safe(name):
    parts = name.replace('\\', '/').split('/')
    return not (name.startswith('/') or any(p in ('..', '') for p in parts[:-1]) or parts[-1] == '..')
with zipfile.ZipFile(src) as z:
    for i in z.infolist():
        print('OUTER', i.filename, i.file_size, i.compress_size, i.date_time)
    inner = [i for i in z.infolist() if not i.is_dir()]
    assert len(inner) == 1
    data = z.read(inner[0])
jar = os.path.join(out, inner[0].filename)
os.makedirs(out, exist_ok=True)
open(jar, 'wb').write(data)
print('jar sha256', hashlib.sha256(data).hexdigest(), 'size', len(data), 'testzip:', end=' ')
n = skipped = 0
with zipfile.ZipFile(jar) as j:
    bad = j.testzip()
    print(bad)
    for i in j.infolist():
        if i.is_dir():
            continue
        if not safe(i.filename):
            skipped += 1
            print('SKIP unsafe entry', repr(i.filename))
            continue
        p = os.path.join(out, 'app', i.filename)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with j.open(i) as f, open(p, 'wb') as g:
            g.write(f.read())
        n += 1
print('extracted', n, 'skipped', skipped)
