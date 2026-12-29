"""Index QEMU evidence without changing individual curl, monitor or packet files."""
from pathlib import Path
import sys,json,re,hashlib,subprocess as sp,os
o=Path(sys.argv[1]).resolve()
assert o==Path(__file__).resolve().parent or (o.parent==Path(__file__).resolve().parent and o.name.startswith('replay-'))
summary=[]
def raw(path):
    return path.read_bytes() if path.exists() else b''
for d in sorted(p for p in o.iterdir() if (p/'qemu.cmd').exists()):
    monitor=(d/'monitor.txt').read_text()
    rec=dict(case=d.name,pid=int(re.search(r'pid (\d+)',monitor)[1]),exit=monitor.strip().splitlines()[-1].split()[-1],
             host_forward=int((d/'host_port.txt').read_text()) if (d/'host_port.txt').exists() else None,
             console_bytes=len(raw(d/'console.log')),tx_ff84=raw(d/'tx-ff84.log')[:1024].decode('ascii','backslashreplace'),probes=[])
    if (d/'guest.pcap').is_file():
        for dest,flags in [('packets.txt',['-tttt','-nn','-v','-e']),('udp514.txt',['-nn','-A','udp','port','514'])]:
            with (d/dest).open('wb') as f:
                sp.run(['tcpdump','-r',str(d/'guest.pcap')]+flags,stdout=f,stderr=sp.STDOUT,check=True,env=dict(os.environ,TZ='UTC'))
    for q in sorted(d.glob('curl*.stdout'),key=lambda p:int(p.stem[4:])):
        data=q.read_bytes()
        err=q.with_suffix('.stderr').read_bytes()
        route=re.search(rb'> GET (\S+) HTTP/',err)
        line=data.split(b'\r\n',1)[0].decode('latin1')
        rec['probes'].append(dict(file=q.name,path=route[1].decode() if route else None,
          curl_exit=int(q.with_suffix('.exit').read_text()),status=line,len=len(data),
          control_bytes=sum(c<32 and c not in (9,10,13) for c in data),
          sha256=hashlib.sha256(data).hexdigest()))
    summary.append(rec)
(o/'runs.json').write_text(json.dumps(summary,indent=2,ensure_ascii=False)+'\n')
# Byte-exact concatenation of the separate per-probe response files, in time order.
d=o/'stream-chain'
if d.is_dir():
    group=next(x for x in summary if x['case']=='stream-chain')
    (o/'probes.txt').write_bytes(b''.join((d/x['file']).read_bytes() for x in group['probes']))
    (o/'netstat.txt').write_bytes((d/'netstat.txt').read_bytes())
    (o/'console.log').write_bytes((d/'console.log').read_bytes())
    (o/'tx-ff84.log').write_bytes((d/'tx-ff84.log').read_bytes())
    (o/'http.tsv').write_text('path\tcurl_rc\tstatus\tbytes_including_headers\tcontrol_bytes\tfile\n'+''.join(
        f"{r['path']}\t{r['curl_exit']}\t{r['status']}\t{r['len']}\t{r['control_bytes']}\tstream-chain/{r['file']}\n" for r in group['probes']))
    print((o/'http.tsv').read_text())
    pkt=(d/'packets.txt').read_text(errors='replace')
    bl=(d/'blocks.txt').read_text()
    def body(n): return raw(d/f'curl{n}.stdout').split(b'\r\n\r\n',1)[-1]
    evidence={
        'case':d.name,'host_forward_during_run':group['host_forward'],
        'native_handoff':bool(re.search('00030211 +retf +\n000c002a +cli',bl)),
        'dhcp_ack':'DHCP-Message (53), length 1: ACK' in pkt,
        '10.0.2.15:80 SYN-ACKs':pkt.count('10.0.2.15.80 >') and len(re.findall(r'10\.0\.2\.15\.80 > .*?Flags \[S\.\]',pkt)),
        'pcap_http_200':pkt.count('HTTP/1.1 200 OK'),
        'http_statuses':[x['status'] for x in group['probes']],
        'root_equal_index_and_repeated_root':bool(body(5)) and body(5)==body(9)==body(18),
        'css_matches_kit':body(16)==(Path(__file__).resolve().parents[1]/'_work/streaming_client_kit_v322_20220308/webuidevkit/streamapp/basic.css').read_bytes(),
        'upgrade_information_page':b'Currently Loaded Version' in body(13) and b'V03.22' in body(13) and b'V04.18' in body(13),
        'status_has_closing_html':b'</html>' in body(20),
        'status_has_nontext_controls':any(c<32 and c not in (9,10,13) for c in body(20))}
    (o/'verification.json').write_text(json.dumps(evidence,indent=2)+'\n')
    print(json.dumps(evidence,indent=1))
print('Cases:',len(summary))
