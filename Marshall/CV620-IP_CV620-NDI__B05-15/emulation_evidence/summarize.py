"""Save the untruncated raw GET response from the harness, plus checks of static bodies."""
import json,os,pathlib,hashlib
P=pathlib.Path
out=P(os.environ.get('RESULT_DIR','out'))
boot=out/'boot.json'
if boot.is_file():
    for pr in json.loads(boot.read_text()).get("probes",[]):
        raw=pr.get("resp_head","").encode("latin-1")
        if len(raw)==pr.get("resp_bytes") and raw:
            (out/'harness-http.txt').write_bytes(raw)
with (out/'checks.txt').open('w') as log:
    for d in [out,out/'late']:
        info=json.loads((d/'virt.json').read_text())
        print(d,info.get('stages'),info.get('returncode'),file=log)
        for row in info['http']:
            print(row['stage'],row['path'],row['status'] or 'no HTTP response','curl',row['curl_rc'],row['body_bytes'],'bytes',file=log)
        src=P('_work/rootfs/var/www')
        for tag,path in {'root':'index.htm','login':'en/login.html','maintenance':'en/maintenance.html','maint':'fw_upgrade/MaintJ.htm'}.items():
            body=d/f'static-{tag}.body'
            if body.is_file():
                data=body.read_bytes()
                print('MATCH' if data==(src/path).read_bytes() else 'DIFFER',hashlib.sha256(data).hexdigest(),body,path,file=log)
