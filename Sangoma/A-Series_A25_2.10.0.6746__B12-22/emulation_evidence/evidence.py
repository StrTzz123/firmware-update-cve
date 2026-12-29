"""Retain the guest TTY bytes and a short allowlist of runtime labels, no RAM images."""
from pathlib import Path
import os,re,struct,hashlib
W=Path(os.environ['W'])
O=Path(os.environ['O'])
start=0x8085b2f0
prefix=b'Installing driver for dma...'
labels=['/tyCo/0','/xdrv/eth0','/xdrv/spi','bcm0','lo0','tRootTask','tNetTask','tDhcpcReadTask','tDhcpcStateTask','tTffsPTask','tLogTask','tInitShow','tGwStart','tDspJob','tTone','tHttp','tHTTP','tWeb','tWebTask','tSIP','RFS1','index.htm.lz','upgrade.htm.lz']
for snap in sorted(W.glob('*.ram')):
    tag=snap.stem[:-1]
    n=snap.stem[-1]
    out=O/tag
    if not out.is_dir():continue
    d=snap.read_bytes()
    assert len(d)==0x1000000-0x85b2f0
    a=d.find(prefix)
    with (out/('guest-'+n+'.txt')).open('w') as fp:
        def log(*v): print(*v,file=fp)
        log('QMP pmemsave guest range [0x0085b2f0,0x01000000), snapshot',n)
        log('Original bytes from TTY buffer, separate from emulated Malta serial output')
        if a>=0:
            q=next(x for x in [a+0x22c,a+0x402c,a+0x1001c] if d[x:x+4]==struct.pack('>I',start+a))
            put,get,capacity,ptr=struct.unpack_from('>IIII',d,q-12)
            log('TTY indices put/get',put,get,'metadata',hex(start+q-12))
            log('TTY start',hex(start+a),'buffer pointer',hex(ptr),'ring allocation',capacity)
            if ptr==start+a and capacity in [513,16385,65536]:
                assert 0<=get<=put<capacity
                text=d[a+get:a+put]
                log('queued bytes',len(text),'possibly full:',len(text)==capacity-1)
                log('sha256',hashlib.sha256(text).hexdigest())
                fn=out/('tty-'+n+'.log')
                fn.write_bytes(text)
                (out/'tty-buffer.log').write_bytes(text)
            else:log('TTY buffer metadata not verified, no extraction')
        else:log('TTY marker absent at this snapshot')
        log('Selected runtime name strings with guest virtual addresses; presence alone does not prove a running task or listener.')
        for label in labels:
            pos=d.find(label.encode()+(b'' if label=='RFS1' else b'\x00'))
            if pos>=0:log(hex(start+pos),label)
        for name in ('index.htm.lz','upgrade.htm.lz'):
            for volume in ('rootfs','backup'):
                payload=(W/volume/'html'/name).read_bytes()
                i=d.find(payload)
                if i>=0:log(hex(start+i),'exact full byte match',volume,name,len(payload),'bytes')
        fw=Path('sample.fw').read_bytes()
        for name,b in [('primary RFS_HTML',fw[0x66:0xdb186]),('backup RFS', (W/'backup.rfs').read_bytes() if (W/'backup.rfs').exists() else b'')]:
            if b and d.find(b)>=0: log(hex(start+d.index(b)),'full byte match',name,len(b))
