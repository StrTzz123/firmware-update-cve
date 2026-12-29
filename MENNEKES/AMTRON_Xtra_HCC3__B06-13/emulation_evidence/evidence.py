"""Summarize the MCU runs, retaining raw QEMU and curl output separately."""
from pathlib import Path
import hashlib, json, os, re, shutil, sys, socket, struct
out=Path(os.getenv("B0613_OUT","out"))
best=sys.argv[1]
def parse_frames(run):
    raw=(run/"trace.log").read_bytes()
    lines=["direction\tlength\tprotocol\tsource\tdestination\tTCP flags"]
    for direction,n,h in re.findall(rb'\[mac\] ([RT]) (\d+) ([0-9a-f]{28,108})\n',raw):
        b=bytes.fromhex(h.decode())
        row=[{"R":"RX","T":"TX"}[direction.decode()],n.decode()]
        et=int.from_bytes(b[12:14],"big")
        if et==0x800 and len(b)>=38:
            kind=b[23]
            flags=""
            ports=14+(b[14]&15)*4
            sport,dport=("","")
            if kind in (6,17) and len(b)>=ports+4:
                src,dst=struct.unpack_from("!HH",b,ports)
                sport,dport=":"+str(src),":"+str(dst)
            if kind==6 and len(b)>ports+13:
                flags="|".join(name for i,name in enumerate(["FIN","SYN","RST","PSH","ACK","URG","ECE","CWR"]) if b[ports+13]>>i&1)
            row += [{2:"IGMP",6:"TCP",17:"UDP"}.get(kind,str(kind)),socket.inet_ntoa(b[26:30])+sport,socket.inet_ntoa(b[30:34])+dport,flags]
        elif et==0x806 and len(b)>=42:
            row+=["ARP",socket.inet_ntoa(b[28:32]),socket.inet_ntoa(b[38:42]),""]
        else:
            row+=[hex(et),"","",""]
        lines.append("\t".join(row))
    (run/"frames.tsv").write_text("\n".join(lines)+"\n")
    return len(lines)-1
summary=[]
for name in ('stock','memory','clocks','extmem','blank','otp','uart','adc','lan','long','rtc','final'):
    run=out/name
    if not (run/'exit.txt').is_file(): continue
    entry=dict(run=name,start=(run/"start.txt").read_text().strip(),exit=(run/"exit.txt").read_text().strip())
    raw=(run/"trace.log").read_bytes()
    entry['trace_bytes']=len(raw)
    entry['trace_total']=int((run/'trace-bytes.txt').read_text())
    entry['faults']=[s.decode() for s in re.findall(rb'(?:[.]{3}at fault address|qemu: fatal:).*',raw)]
    uart=(run/'uart5.log').read_bytes()
    entry['uart5_bytes']=len(uart)
    entry['listeners_message']=b'Listeners Started' in uart
    if (run/"forwards.json").exists():
        entry['mac_frames_logged']=parse_frames(run)
        entry['when']=(run/'when.txt').read_text().strip()
        entry['probes']=[]
        for g,h in json.loads((run/'forwards.json').read_text()).items():
            body=(run/('http-'+g+'.raw')).read_bytes()
            entry['probes'].append(dict(guest_port=int(g),host_port=h,method='GET',path='/',curl_exit=int((run/('http-'+g+'.exit')).read_text()),response_bytes=len(body),status=body.partition(b'\r\n')[0][:120].decode('latin1'),sha256=hashlib.sha256(body).hexdigest()))
    summary.append(entry)
(out/'runs.json').write_text(json.dumps(summary,indent=2)+'\n')
r=out/best
shutil.copyfile(r/'uart5.log',out/'console.log')
(out/'console.txt').write_bytes((r/'uart5.log').read_bytes().replace(b'\r',b'\n'))
shutil.copyfile(r/('ss-ready.txt' if (r/'ss-ready.txt').exists() else 'ss.txt'),out/'netstat.txt')
shutil.copyfile(r/'usernet.txt',out/'usernet.txt')
with (out/'probes.txt').open('wb') as f:
    for g,h in json.loads((r/'forwards.json').read_text()).items():
        f.write(('=== 127.0.0.1:%d -> 192.168.0.100:%s ===\n'%(h,g)).encode())
        for ext in ['cmd','exit','log','raw']:
            file=r/('http-'+g+'.'+ext)
            f.write(('\n--- '+file.name+' ---\n').encode())
            f.write(file.read_bytes())
        f.write(b'\n')

if (r/'slots-ready.txt').exists():
    with (out/'slots.tsv').open('w') as f:
        f.write('stage\tindex\ttype\thandle\tport_le16\n')
        for stage in ['early','ready','end']:
            s=(r/('slots-'+stage+'.txt')).read_text()
            buf=bytes(int(x,16) for x in re.findall(r'0x([0-9a-fA-F]{2})\b',s))
            assert len(buf)==7*12
            for j in range(7):
                a=buf[j*12:j*12+12]
                f.write('%s\t%d\t%d\t%d\t%d\n'%(stage,j,a[0],a[8],int.from_bytes(a[10:12],'little')))
fw=Path("sample.fw").read_bytes()
with (out/'response-check.txt').open("w") as f:
    for name in ('rtc','final'):
        p=out/name/'http-25000.raw'
        if not p.exists(): continue
        raw=p.read_bytes()
        header,_,body=raw.partition(b'\r\n\r\n')
        length=re.search(rb'Content-Length: (\d+)',header,re.I)
        title=re.search(rb'<title>([^<]{0,120})</title>',body,re.I)
        print(name, 'raw_bytes',len(raw),'body_bytes',len(body),'curl_exit',(p.parent/'http-25000.exit').read_text().strip(),file=f)
        print('status',header.split(b'\r\n')[0][:100],'length_valid',bool(length and int(length[1])==len(body)),'title',title[1] if title else None,file=f)
        print('sha256_raw',hashlib.sha256(raw).hexdigest(),'sha256_body',hashlib.sha256(body).hexdigest(),file=f)
        if raw:
            print('identical static object offsets', [hex(i) for i in [0x5e2f4,0x13448d] if fw[i:i+len(raw)]==raw],file=f)

