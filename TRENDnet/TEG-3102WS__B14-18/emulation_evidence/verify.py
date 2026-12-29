#!/usr/bin/env python3
"""Cross-check captured curl output with the firmware tree, without network access."""
import os, json, hashlib, re
from pathlib import Path
from urllib.parse import urlsplit
o=Path(os.environ['O'])
w=Path(os.environ['W'])
fw=w/'rootfs/www'
files=0
hits=0
outcome=json.loads((o/'boot.json').read_text())
print('Helper:',outcome.get('outcome'),'rc',(o/'boot.exit').read_text().strip())
assert len((o/'cpio-list.txt').read_bytes().splitlines())==807
for path in (o,o/'board',o/'check'):
    if not path.exists(): continue
    meta=json.loads((path/'malta.json').read_text())
    ser=(path/'console.log').read_bytes()
    print(path.name,'pid',meta['pid'],'QEMU exit',meta['qemu_exit'],'guest snapshots',meta['serial_samples'],'forwarding',meta['port_forwards'])
    assert meta['serial_samples'] and meta['serial_samples']==ser.count(b'[B14:end]')
    assert re.search(rb'\b1 root\s+[0-9:]+ init\r?\n',ser)
    net=(path/'netstat.txt').read_bytes()
    for port,proc in [(80,'uhttpd'),(8000,'uhttpd'),(8022,'dropbear')]:
        match=rb'0\.0\.0\.0:'+str(port).encode()+rb'\s+.*LISTEN\s+\d+/'+proc.encode()
        assert len(re.findall(match,net))==meta['serial_samples']
    home=set()
    for item in meta['probes']:
        data=(path/item['file']).read_bytes()
        hdr,split,body=data.partition(b'\r\n\r\n')
        assert split and item['curl_exit']==0 and item['body_bytes']==len(body)
        assert hdr.split(b'\r\n')[0].decode()==item['status']
        url=urlsplit(item['url'])
        assert url.hostname=='127.0.0.1' and url.port==meta['port_forwards'][str(item['guest_port'])]
        files+=1
        if url.path=='/api':
            print('  GET /api',item['status'],body.decode())
            continue
        ref=fw/('index.html' if url.path=='/' else url.path.lstrip('/'))
        assert ref.resolve().is_relative_to(fw.resolve())
        assert body==ref.read_bytes() and item['matches_firmware'] and ' 200 ' in item['status']
        assert hashlib.sha256(body).hexdigest()==item['body_sha256']
        print(' ',item['file'],len(body),'bytes matched',ref.relative_to(fw))
        hits+=1
        if url.path=='/': home.add(item['guest_port'])
    assert home=={80,8000}
    if path==o/'check':
        print('  Mercury status:',re.findall(rb'Mercury.snos exit=([0-9]+)',ser))
    if path==o/'board':
        print('  Init error:',b'CfaNpInit returned failure' in ser,'reboot:',b'Restarting system' in ser)
print('curl records',files,'byte-exact web files (including repeats)',hits)

