"""Read-only HTTP checks via the SSH server's loopback, without redirects."""
import os, pathlib, shlex, subprocess, json
OUT=pathlib.Path(os.environ['B10_OUT'])

def snapshot(tag, forwards, webport=None, pid=None):
    target=OUT/tag
    target.mkdir(exist_ok=True)
    (target/'forwards.json').write_text(json.dumps(dict(forwards),indent=2)+'\n')
    filt='( '+' or '.join('sport = :'+str(x) for x in forwards.values())+' )'
    ss=subprocess.run(['ss','-lntp',filt],capture_output=True)
    (target/'host-ss.txt').write_bytes(ss.stdout+ss.stderr)
    if pid is not None and f'pid={pid},'.encode() not in ss.stdout:
        raise RuntimeError('QEMU did not bind the loopback ports')
    with (target/'curl.log').open('wb') as log:
        def get(name,port,path,scheme='http'):
            addr='127.0.0.1:'+str(forwards[port])
            cmd=['curl','-q','--noproxy','*','--connect-timeout','2','--max-time','5',
                 '--raw','-sS','-i','--http1.1','-H','Host: '+os.environ.get('GUEST_IP','192.168.0.1'),
                 '-H','Connection: close',scheme+'://'+addr+path]
            r=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            (target/(name+'.http')).write_bytes(r.stdout)
            log.write(('$ '+shlex.join(cmd)+'\n').encode()+r.stderr)
            log.write(('exit=%s, bytes=%d\n'%(r.returncode,len(r.stdout))).encode())
            return r.stdout
        if webport is not None:
            root=get('root',webport,'/')
            if b'/html/top.html' in root:
                top=get('top',webport,'/html/top.html')
                if b'/cgi-bin/webconfig?page=status' in top:
                    get('status',webport,'/cgi-bin/webconfig?page=status')
        else:
            for port in forwards:
                data=get('root-'+str(port),port,'/','https' if port==443 else 'http')
                if b'/html/top.html' in data:
                    top=get('top-'+str(port),port,'/html/top.html')
                    if b'/cgi-bin/webconfig?page=status' in top:
                        get('status-'+str(port),port,'/cgi-bin/webconfig?page=status')
