"""Compare a known public Web UI resource with the base and the supplied update."""
import hashlib, os, sys, tarfile, shlex, subprocess
from pathlib import Path
O,W=map(lambda k:Path(os.environ[k]),['O','W'])
port=int(sys.argv[1])
path='/webman/modules/nsm-AdminCenter/NSMAdminCenter.js'
member='usr/syno/synoman'+path
sha=lambda b: hashlib.sha256(b).hexdigest()
sample=(W/'rootfs'/member).read_bytes()
with tarfile.open(W/'hda1.tar','r:') as t:
    base=t.extractfile(member).read()
url='http://127.0.0.1:%d%s'%(port,path)
cmd=['curl','-q','--noproxy','*','--http1.1','-sS','--connect-timeout','3','--max-time','15','-H','Host: 192.168.76.10','-H','Connection: close','-D',str(O/'asset.headers'),url]
r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
(O/'asset.stderr').write_bytes(r.stderr)
(O/'asset.http-body.raw').write_bytes(r.stdout)
with (O/'asset-check.txt').open('w') as f:
    print(shlex.join(cmd),file=f)
    print('curl exit', r.returncode,file=f)
    for label,b in [('base',base),('sample',sample),('GET',r.stdout)]:
        print(label,len(b),sha(b),file=f)
    print('GET == sample',r.stdout==sample,'GET == base',r.stdout==base,file=f)
