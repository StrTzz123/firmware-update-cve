#!/usr/bin/env python3
"""Keep the original serial logs and export snapshots byte-for-byte."""
import sys,re,json,shutil
from pathlib import Path
def section(b,key):
    marker=key.encode()
    return b.split(b'--- '+marker+b' ---\n',1)[1].split(b'--- END '+marker+b' ---\n',1)[0]
def collect(d):
    data=(d/'ttyS2.log').read_bytes()
    if b'--- START ---' not in data:
        data=(d/'ttyS1.log').read_bytes()
    if b'--- START ---' not in data:
        return
    if b'--- END DMESG ---' in data:
        (d/'kernel.log').write_bytes(section(data,'DMESG'))
    if b'--- END OBSERVER ---' in data:
        (d/'kernel-final.log').write_bytes(data.split(b'--- FINAL DMESG ---\n')[-1].split(b'--- END OBSERVER ---')[0])
    samples=[x.split(b'--- END SNAPSHOT ---')[0] for x in data.split(b'--- SNAPSHOT ---\n')[1:] if b'--- END SNAPSHOT ---' in x]
    if not samples: return
    last=samples[-1]
    for key in ('NETSTAT','SS'):
        (d/(key.lower()+'.txt')).write_bytes(section(last,key))
        (d/(key.lower()+'-all.txt')).write_bytes(b''.join(b'--- SNAPSHOT ---\n'+b'\n'.join(x.split(b'\n')[:2])+b'\n'+section(x,key) for x in samples))
    (d/'network.txt').write_bytes(last.split(b'--- ADDR ---\n')[-1].split(b'--- NETSTAT ---')[0])
    (d/'last-snapshot.txt').write_bytes(last)
    if b'--- SYSV ---' in last:
        (d/'sysv.log').write_bytes(last.split(b'--- SYSV ---\n')[-1])
    print(d,len(samples),samples[-1].splitlines()[:2])
target=Path(sys.argv[1])
for a in sys.argv[2:]: collect(Path('out')/a)
main=Path('out')/sys.argv[-1]
for f in ['console.log','kernel.log','kernel-final.log','netstat.txt','netstat-all.txt','ss.txt','network.txt','usernet.txt','host-ss.txt','ports.json','probes.txt','http-client.json','last-snapshot.txt']:
    if (main/f).is_file(): shutil.copyfile(main/f,target/f)

