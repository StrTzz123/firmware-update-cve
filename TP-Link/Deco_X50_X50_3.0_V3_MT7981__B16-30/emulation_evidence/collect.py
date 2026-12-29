"""Preserve raw serial slices and check HTTP bodies against the original SquashFS."""
import hashlib, json, os, re, shutil
from pathlib import Path
o=Path(os.environ["O"])
w=Path(os.environ["W"])
root=w/"rootfs/www"
runs={}
probes=[]
def digest(data): return hashlib.sha256(data).hexdigest()
def section(data,begin,end):
    m=re.findall(rb'(?m)^=== '+begin+rb' ===\r*\n(.*?)^=== '+end+rb' ===\r*\n',data, re.S)
    return m[-1] if m else b''
with (o/"probes.txt").open('wb') as combined:
    for name in ("vendor","native","full","lan","bridge"):
        d=o/name
        if not (d/"run.json").exists(): continue
        r=json.loads((d/"run.json").read_text())
        data=(d/"observer.log").read_bytes()
        con=(d/"console.log").read_bytes()
        snaps=re.findall(rb'^=== SNAP [^\n]*? uptime ([.0-9]+) [^\n]*\n(.*?)^=== end snap ===',data,re.S|re.M)
        r["observations"]=[{"uptime":float(u),"bootdone":(b'firmware /tmp/dut_bootdone present' in x) if b'firmware /tmp/dut_bootdone ' in x else None,
                             "http_listener":bool(re.search(rb'^tcp +[^\n]*:80 +[^\n]*/uhttpd',x,re.M)),
                             "https_listener":bool(re.search(rb'^tcp +[^\n]*:443 +[^\n]*/uhttpd',x,re.M)),
                             "local_fw_listener":b'127.0.0.1:20003 ' in x} for u,x in snaps]
        r["serial_bytes"]=len(con)
        r["tx_timeouts"]=con.count(b'TX timeout on queue')
        r["kernel_panic_in_console"]=b'Kernel panic' in con
        runs[name]=r
        if snaps:
            x=snaps[-1][1]
            for key,end,fn in [(b'netstat',b'end netstat','netstat.txt'),(b'ps',b'netstat','ps.txt'),(b'addr',b'ps','network.txt')]:
                part=section(x,key,end)
                if key==b'addr' and b'=== ubus system info ===' in part:
                    (d/'ubus.txt').write_bytes(section(x,b'ubus system info',b'ps'))
                    part=part.split(b'=== ubus system info ===')[0]
                if part: (d/fn).write_bytes(part)
        for prefix in ('','late-','lan-'):
            for scheme in ('http','https'):
                for tag,uri,rel in [('root','/','index.html'),('index','/webpages/index.html','webpages/index.html')]:
                    path=d/f'{prefix}{scheme}-{tag}.txt'
                    if not path.exists():continue
                    raw=path.read_bytes()
                    reference=(root/rel).read_bytes()
                    head,sep,body=raw.partition(b'\r\n\r\n')
                    log=(d/'run.log').read_text()
                    rc=re.search(r'(?m)^\S+ '+re.escape(path.stem)+r' curl rc (\d+)',log)
                    p={'source':str(path.relative_to(o)), 'curl_rc':int(rc[1]) if rc else None, 'stderr':path.with_suffix('.stderr').read_text().strip(),'scheme':scheme,'uri':uri,
                       'status':head.split(b'\r\n')[0].decode('latin1'),'bytes':len(raw),'body_bytes':len(body),
                       'body_sha256':digest(body),'firmware_file':'/www/'+rel,'firmware_sha256':digest(reference),
                       'exact_match':bool(sep and body==reference),'offset_in_probes_txt':combined.tell()}
                    probes.append(p)
                    combined.write(raw)
for fn in ('console.log','observer.log','netstat.txt','ps.txt','network.txt','ubus.txt'):
    src=o/'bridge'/fn
    if src.is_file():shutil.copyfile(src,o/fn)
out={'tool':json.loads((o/'boot.json').read_text()) if (o/'boot.json').is_file() else None,'qemu':runs,'http':probes}
(o/'results.json').write_text(json.dumps(out,indent=2)+'\n')
with (o/'http-checks.tsv').open('w') as f:
    for i,p in enumerate(probes):
        if not i:print(*p,sep='\t',file=f)
        print(*p.values(),sep='\t',file=f)
print('Saved runs:',list(runs),'attempts:',len(probes),'firmware body matches:',sum(int(p['exact_match']) for p in probes))
