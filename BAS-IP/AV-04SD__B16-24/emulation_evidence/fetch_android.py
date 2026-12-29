import concurrent.futures, hashlib, subprocess, pathlib, os
base=pathlib.Path('_work')
url='https://dl.google.com/android/repository/sys-img/android/armeabi-v7a-19_r05.zip'
size=159871567
chunk=5000000
parts=base/'chunks'
parts.mkdir(exist_ok=True)
def part(i):
    f=parts/('%03d'%i)
    lo=i*chunk
    hi=min(size,lo+chunk)
    for attempt in range(4):
        start=lo+(f.stat().st_size if f.exists() else 0)
        if start==hi:break
        if start>hi: raise ValueError(f)
        subprocess.run(['curl','-q','-fsSL','--connect-timeout','15','--max-time','110','--max-filesize',str(hi-start),'-r',f'{start}-{hi-1}',url],stdout=f.open('ab'))
    assert f.stat().st_size==hi-lo, f
    print(f,'OK',flush=True)
    return f
with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
    chunks=list(ex.map(part,range((size+chunk-1)//chunk)))
with (base/'android19.zip').open('wb') as out:
    for f in chunks:out.write(f.read_bytes())
assert hashlib.sha1((base/'android19.zip').read_bytes()).hexdigest()=='d1a5fd4f2e1c013c3d3d9bfe7e9db908c3ed56fa'
print('Android API19 armv7a r05 checksum OK')
