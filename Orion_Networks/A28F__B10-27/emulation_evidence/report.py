"""Index exact per-run files and identify startup landmarks from the embedded VxWorks symbol records."""
from pathlib import Path
import os,shutil,struct,re,subprocess,json
out=Path(os.environ['OUT'])
w=Path(os.environ['W'])
main=out/'modelirq11netlong'
check=out/'modelirq11netcheck'
rom=out/'modelromirq10fatwait'
runs=sorted([d for d in out.iterdir() if d.is_dir() and (d/'argv.txt').exists()],key=lambda d:(d/'argv.txt').stat().st_mtime_ns)
with open(out/'runs.tsv','w') as table:
    print('run','PID','observed_s','QEMU_exit','uart_bytes','stored_trace_bytes','total_stderr_bytes','forward_port','curl_exit','early_curl_exit',sep='\t',file=table)
    for d in runs:
        def get(fn):
            return (d/fn).read_text().strip() if (d/fn).exists() else '-'
        state=get('state.txt')
        uart=d/('uart.log=on' if d.name=='model1' else 'uart.log')
        samples=re.findall(r'=== ([\d.]+) s ===',state)
        print(d.name,state.split()[1],samples[-1] if samples else '-',state.split()[-1],uart.stat().st_size if uart.exists() else '-',(d/'trace.log').stat().st_size,get('trace.bytes'),get('host_port.txt'),get('curl.exit'),get('early-curl.exit'),sep='\t',file=table)
        assert state.endswith('QEMU return code 0'),d
for src,name in [(main/'uart.log','console.log'),(rom/'uart.log','bootstrap.log'),(check/'probes.txt','probes.txt'),(check/'early-probes.txt','probes-early.txt'),(check/'netstat.txt','netstat.txt'),(check/'usernet.txt','usernet.txt')]:
    shutil.copyfile(src,out/name)
cap=check/'guest.pcap'
with open(check/'frames.txt','wb') as f:
    subprocess.run(['tcpdump','-nn','-tt','-e','-r',str(cap)],stdout=f,stderr=subprocess.STDOUT,check=True)
# This sample includes runtime symbol records in .data despite its stripped ELF.
# Keep only boot milestones whose entry PC actually occurs in the QEMU translation trace.
b=(w/'images/NOS.bin').read_bytes()
select=set('usrInit sysHwInit usrRoot sysHwInit2 usrAppInit ipnet_ip4_init ipnet_ip6_init ipnet_if_init ipnet_loopback_if_init ipnet_usr_sock_init flashDrvLibInit flashFsLibInit bcmEndLoad bcmInit bcm_tms_ssp_init bcm_tms_vlan_init'.split())
syms={}
for off in range(0x1278e7c,0x13164d8,20):
    addr,pc=struct.unpack_from('>II',b,off)
    pos=addr-0x80100000+0x80
    name=b[pos:pos+64].split(b'\0')[0].decode('ascii','ignore')
    if name in select: syms[pc]=name
with open(out/'milestones.tsv','w') as fp:
    print('run','trace_line','PC','symbol (first translated block, not proof of success)',sep='\t',file=fp)
    for d in [main,check]:
        rem=syms.copy()
        for n,line in enumerate((d/'trace.log').read_bytes().splitlines(),1):
            if re.match(rb'^0x[0-9a-f]{8}:',line):
                pc=int(line[:10],16)
                if pc in rem:print(d.name,n,hex(pc),rem.pop(pc),sep='\t',file=fp)
for stem in ('boot','profile'):
    assert json.loads((out/(stem+'.json')).read_text())==json.loads((out/(stem+'.log')).read_text())
print('Number of QEMU launches',len(runs))
