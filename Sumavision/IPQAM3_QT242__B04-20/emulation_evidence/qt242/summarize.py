"""Describe a completed run using its artifacts, leaving the evidence unchanged."""
import json,re,sys,hashlib
from pathlib import Path
here=Path(__file__).resolve().parent
d=here/sys.argv[1]
def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
serial=(d/'usart0.log').read_bytes()
state=(d/'state.txt').read_text()
guest=(d/'guestnet.txt').read_text()
start,pid=state.split()[0],state.split()[2]
stop=re.search(r'^exit (-?\d+) (\S+)',state,re.M)
assert stop
assert (d/'trace.log').stat().st_size==min(int((d/'trace.bytes').read_text()),8*1024**2)
tcp=sorted({int(p) for p in re.findall(r'TCP [0-9.]+:(\d+) .* LISTEN',guest)})
udp=sorted({int(p) for p in re.findall(r'UDP [0-9.]+:(\d+) ',guest)})
http=[]
for url,fn,ex in [('/', 'probes.txt', 'curl.exit'),('/home.asp','home.txt','home.exit')]:
    if not (d/fn).exists():continue
    raw=(d/fn).read_bytes()
    lines=re.findall(rb'^< ([^\r\n]+)',raw,re.M)
    resp={'path':url,'curl_exit':int((d/ex).read_text()),'status':lines[0].decode('latin-1') if lines else None,'raw_log':fn,'log_sha256':sha(d/fn)}
    for k in ['Server','Location','Content-Type','Content-Length']:
        for line in lines:
            if line.lower().startswith(k.encode().lower()+b':'):
                resp[k]=line.split(b':',1)[1].strip().decode('latin-1')
    http.append(resp)
load=re.search(r'load enabled (\d+) loaded (\d+)',guest)
report={'sample_sha256':sha(Path('sample.fw')),'probe':json.loads((here/'boot.json').read_text())['outcome'],'qemu':{'run':d.name,'pid':int(pid),'utc_start':start,'utc_end':stop[2],'exit':int(stop[1]),'cpu':'arm926','os':'VxWorks 5.5.1','machine':'none','test_boot_cfg':True,'emulated_fpga_config_pins':True,'fpga_fabric':False,'physical_upgrade_tested':False},'observed':{'banner':b'Runtime Version: 5.5.1' in serial,'mounted_dosfs':b'Attached to DosFs done.' in serial,'card_config':b'cardBootCfgInit finished!' in serial,'module_in_moduleShow':b'appFile.out' in serial,'loaded_flag_at_snapshot':int(load[2]) if load else None,'fpga_config_messages':serial.count(b'config fpga ok.'),'no_eeprom':b'eeprom has not been initial' in serial,'card_timeouts':serial.count(b'RequestMsg to card 255 timeout'),'psi_timeouts':serial.count(b'set psi send time out'),'guest_network_source':'guestnet.txt at final QMP stop','tcp_listen':tcp,'udp_bound':udp,'host_loopback_port':int((d/'host_port').read_text()),'http':http}}
(d/'summary.json').write_text(json.dumps(report,indent=2,ensure_ascii=False)+'\n')
