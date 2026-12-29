import sys, crypt, hashlib
p = sys.argv[1]
data = open(p, 'rb').read()
count = int.from_bytes(data[:4], 'little')
pos = 4
def field():
    global pos
    n = data[pos]; pos += 1
    s = data[pos:pos+n]; pos += n
    return s.decode('latin1')
rows = [(field(), field()) for i in range(count)]
print('file', p, 'bytes', len(data), 'sha256', hashlib.sha256(data).hexdigest())
print('declared records', count, 'parsed', len(rows), 'consumed', pos, 'last record', rows[-1])
kv = dict(r for r in rows if r[0])
want = ['http_enable','http_username','http_passwd','http_lanport','http_wanport','https_enable','remote_management','http_passwd_x',
        'telnetd_enable','telnetd_port','ssh_enable','enable_remote_manager','remote_manager_srvip','app_wdown_enable','app_wdown_srvip','app_wdown_srvport',
        'lan_ipaddr','lan_netmask','http_redirect','https_redirect','dist_type','router_name','firmver','firmver_sub','fw_version','boardrev','boot_hw_model']
for k in want:
    if k in kv:
        off = data.find(k.encode() + bytes([len(kv[k])]))
        print('  %-24s = %r   (key@0x%x)' % (k, kv[k], off))
h = kv['http_passwd']
print('crypt(admin, salt=%r) = %r  match=%s' % (h[:2], crypt.crypt('admin', h[:2]), crypt.crypt('admin', h[:2]) == h))
for pw in ('Admin','admin1','password','root','1234',''):
    c = crypt.crypt(pw, h[:2])
    print('   crypt(%r) = %r match=%s' % (pw, c, c == h))
