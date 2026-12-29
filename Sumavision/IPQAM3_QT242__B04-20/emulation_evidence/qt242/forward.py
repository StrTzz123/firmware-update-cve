"""QEMU user networking on loopback. Only GET / and the exact local /home.asp redirect are supported."""
import os, socket, subprocess as sp, shlex
def attach(args,out):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    p = args.index('-nic')
    args[p:p+2] = ['-netdev', f'user,id=local,restrict=on,ipv6=off,net=192.168.1.0/24,host=192.168.1.2,hostfwd=tcp:127.0.0.1:{port}-192.168.1.101:80','-object',f'filter-dump,id=frames,netdev=local,file={out}/emac.pcap']
    (out/'host_port').write_text(str(port)+'\n')
    return port
def probe(port,proc,out):
    ss=sp.run(['ss','-H','-lntup'],stdout=sp.PIPE,text=True,check=True)
    rows = [s for s in ss.stdout.splitlines(True) if f'pid={proc.pid},' in s]
    (out/'netstat.txt').write_text(''.join(rows))
    if not any(f'127.0.0.1:{port} ' in s for s in rows):
        raise ValueError('loopback forward not owned by this QEMU')
    curl=['curl','-q','--noproxy','*','-iv','--raw','--http1.1','--connect-timeout','3','--max-time','7','-H','Host: 192.168.1.101','-H','Connection: close',f'http://127.0.0.1:{port}/']
    (out/'curl.sh').write_text(shlex.join(curl)+'\n')
    with (out/'probes.txt').open('wb') as f:
        rc=sp.run(curl,stdout=f,stderr=sp.STDOUT).returncode
    (out/'curl.exit').write_text(str(rc)+'\n')
    # Only follow this firmware's exact same-guest root redirect on the same local forward.
    if os.getenv('FOLLOW_HOME') and rc==0 and b'Location: http://192.168.1.101/home.asp\r\n' in (out/'probes.txt').read_bytes():
        sub=curl[:-1]+[curl[-1]+'home.asp']
        (out/'curl-home.sh').write_text(shlex.join(sub)+'\n')
        with (out/'home.txt').open('wb') as f:
            ret=sp.run(sub,stdout=f,stderr=sp.STDOUT).returncode
        (out/'home.exit').write_text(str(ret)+'\n')
