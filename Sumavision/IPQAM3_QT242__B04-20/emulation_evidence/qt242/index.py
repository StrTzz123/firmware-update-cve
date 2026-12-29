from pathlib import Path
import re,sys
base=Path(__file__).parent
items=['baseline','format','reboot','inspect','install','module','fixturetest','populate','auto','http','emactest','macb','logic','full','web','final']
with (base/'runs.tsv').open('w') as f:
    print('run','utc_start','pid','utc_finish','qemu_exit','uart_bytes','load_flag','host_port','curl_exit','http_result','trace_bytes','trace_stored',sep='\t',file=f)
    for name in items:
        p=base/name
        if not (p/'state.txt').is_file():continue
        def get(fn):
            return (p/fn).read_text(errors='replace').strip() if (p/fn).is_file() else '-'
        state=get('state.txt')
        start,pid=state.split()[0],state.split()[2]
        end=re.search(r'^exit (-?\d+) (\S+)',state,re.M)
        load=re.search(r'load enabled \d+ loaded (\d+)',get('guestnet.txt'))
        http=re.search(r'^(?:< HTTP/|HTTP/|curl: ).*',get('probes.txt'),re.M)
        print(name,start,pid,end[2] if end else '-',end[1] if end else '-',(p/'usart0.log').stat().st_size,load[1] if load else '-',get('host_port'),get('curl.exit'),http[0] if http else '-',get('trace.bytes'),(p/'trace.log').stat().st_size,sep='\t',file=f)
