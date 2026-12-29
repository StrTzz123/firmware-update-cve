"""Fetch only static assets linked in the observed login page. No cookie jar."""
from http_capture import OUT,capture
import json,subprocess
dest=OUT/'managed'
port=json.loads((dest/'forwards.json').read_text())['80']
pid=(dest/'run.log').read_text().split()[2]
live=subprocess.check_output(['ss','-lntp','sport','=',':'+str(port)],text=True)
if 'pid='+pid+',' not in live: raise SystemExit('managed guest is not running')
root=(dest/'80_http/root.http').read_bytes()
pages=[(f,'/'+f) for f in ('style.css','comm.js','xmlUtil.js','cookieUtil.js') if ('"'+f+'"').encode() in root]
if pages: capture(port,'managed/assets_',pages=pages,host='192.168.1.179')
