import os, subprocess as sp, sys, hashlib, lzma, re, concurrent.futures
from pathlib import Path
d=Path('_work/debs')
d.mkdir(exist_ok=True,parents=True)
base='https://mirrors.tuna.tsinghua.edu.cn/ubuntu/'
def get(rel,p,sha=None):
    def validate():
        return p.exists() and (sha is None or hashlib.sha256(p.read_bytes()).hexdigest()==sha)
    if not validate():
        sp.run(['curl','-q','-fsSL','--retry','3','--connect-timeout','12','--max-time','150',base+rel,'-o',str(p)],check=True)
    if not validate(): raise ValueError(rel)
def fetch(suite,names):
    prefix='dists/'+suite+'/'
    sig=d/(suite+'-InRelease')
    get(prefix+'InRelease',sig)
    sp.run(['gpgv','--keyring','/usr/share/keyrings/ubuntu-archive-keyring.gpg',sig],check=True)
    path='main/binary-amd64/Packages.xz'
    sha=next(x.split()[0] for x in sig.read_text().splitlines() if x.endswith(' '+path) and len(x.split()[0])==64)
    idx=d/(suite+'-Packages.xz')
    get(prefix+path,idx,sha)
    index={}
    for para in lzma.decompress(idx.read_bytes()).decode().strip().split('\n\n'):
        fields=dict(line.split(': ',1) for line in para.splitlines() if ': ' in line and not line.startswith(' '))
        if 'Package' in fields: index[fields['Package']]=fields
    def download(n):
        rec=index[n]
        p=d/(n+'.deb')
        get(rec['Filename'],p,rec['SHA256'])
        print(suite,n,rec['Version'],rec['SHA256'],base+rec['Filename'],flush=True)
        return p
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        for p in pool.map(download,names.split()):
            dest='_work/kernel' if p.name.startswith('linux-') else '_work/os'
            sp.run(['dpkg-deb','-x',str(p),dest],check=True)
if __name__=='__main__':
    fetch('jammy','linux-image-5.15.0-1004-kvm linux-modules-5.15.0-1004-kvm')
    fetch('bionic','busybox-static bash libc6 libgcc1 libstdc++6 zlib1g libtinfo5 libncurses5 libncursesw5 libselinux1 libpcre3 libprocps6 procps net-tools mysql-server-core-5.7 mysql-client-core-5.7 libaio1 libnuma1 libedit2 libbsd0 libssl1.1 liblz4-1 libwrap0 libatomic1 libfreetype6 libpng16-16 libfontconfig1 fontconfig-config libexpat1 libsystemd0 liblzma5 libgcrypt20 libgpg-error0 libcap2 libidn11')
