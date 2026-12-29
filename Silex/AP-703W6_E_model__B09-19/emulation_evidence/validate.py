"""Summarize the observed guest timeline and check HTTP bodies without rewriting captures."""
import json, re, pathlib,hashlib
p=pathlib.Path('out')
d=p/'pass5'
target=p/'manual-boot.json'
data=json.loads(target.read_text())
g=(d/'guest.log').read_bytes()
snaps=re.findall(rb'=== guest snapshot [0-9]+ ===.*?=== snapshot done ===\r?\n',g,re.S)
timeline={}
for frame in snaps:
    n=int(frame.splitlines()[0].split()[3])
    up=float(frame.splitlines()[1].split()[0])
    for label, pattern in [('procd',rb'\n/sbin/procd\n'),('bridge',rb'master br-lan'),('http',rb':80 +.*LISTEN +[0-9]+/lighttpd'),('boot_progress_10',rb'boot_progress=10\n')]:
        if re.search(pattern,frame): timeline.setdefault(label,{'snapshot':n, 'guest_uptime_s':up})
data['first_observed']=timeline
data['checks']={}
print('First observations in complete snapshots',timeline)
bodies={}
for file in ['early-probes.txt','probes.txt','repeat-probes.txt','login.htm.http','main.js.http','main.css.http','login.css.http']:
    if not (d/file).is_file(): continue
    raw=(d/file).read_bytes()
    hdr,_,body=raw.partition(b'\r\n\r\n')
    bodies[file]=body
    prefix=file.replace('probes.txt','curl').removesuffix('.http')
    status=hdr.partition(b'\r\n')[0].decode('latin1')
    length=re.search(br'(?i)Content-Length: *(\d+)',hdr)
    info={'status':status,'curl_exit':int((d/(prefix+'.exit')).read_text()),'body_bytes':len(body),'length_matches':len(body)==int(length[1]) if length else None,'cgi_error':b'CGI error' in body,'sha256':hashlib.sha256(body).hexdigest()}
    if file.endswith('.css.http'):
        css=pathlib.Path('_work/rootfs/usr/share/www_ap703w6em/css')/file[:-5]
        info['matches_firmware']=css.read_bytes()==body
    data['checks'][file]=info
    print(file,info)
data['home_stable']=len({bodies.get(n) for n in ('early-probes.txt','probes.txt','repeat-probes.txt')})==1 and bool(bodies.get('probes.txt'))
data['login_form']=all(x in bodies.get('login.htm.http',b'') for x in (b'Welcome to AP-703W6 E model',b'<form ',b'type=password',b'Ver 2.2.0'))
data['final_boot_progress_10']=b'[lab] boot_progress=10' in snaps[-1]
data['lighttpd_config_ok']=b'[lab] lighttpd config check=0' in g
data['network_mode']='Wired only' if b'[lab] network_mode=Wired only' in g else 'unconfirmed'
data['outcome']='WiredUIReady' if (data['home_stable'] and data['login_form'] and data['lighttpd_config_ok'] and data['final_boot_progress_10']) else 'ReviewCaptures'
target.write_text(json.dumps(data,indent=2,ensure_ascii=False)+'\n')
print('Three consistent root bodies',data['home_stable'],'login form',data['login_form'],'config check',data['lighttpd_config_ok'],'progress=10',data['final_boot_progress_10'])
print('outcome',data['outcome'])
