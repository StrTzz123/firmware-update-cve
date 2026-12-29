"""Compare the raw HTTP files from completed replays with the primary run."""
from pathlib import Path
import json,hashlib
o=Path(__file__).resolve().parent
for replay in sorted(o.glob('replay-*')):
    if not (replay/'verification.json').exists(): continue
    group=json.loads((replay/'verification.json').read_text())
    print(replay.name, 'handoff',group['native_handoff'],'ACK',group['dhcp_ack'],'200',group['pcap_http_200'])
    for p in sorted((o/'stream-chain').glob('curl*.stdout'),key=lambda p:int(p.stem[4:])):
        q=replay/'stream-chain'/p.name
        if not q.is_file(): print(p.name,'missing'); continue
        checked=q.read_bytes()
        print(p.name,len(checked),hashlib.sha256(checked).hexdigest(),'same' if checked==p.read_bytes() else 'different')
    sig=replay/'rupdate-pic/udp514.txt'
    if sig.exists():
        print('update meta download aborted',b'ERROR: Cannot download the update meta file.' in sig.read_bytes())
