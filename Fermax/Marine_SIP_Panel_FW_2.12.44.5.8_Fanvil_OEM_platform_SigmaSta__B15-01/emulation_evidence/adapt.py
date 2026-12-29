from pathlib import Path
import difflib,os
base=Path(os.environ['BASE'])
work=base/'_work'
orig=(work/'rootfs/etc/init.d/sigmastar_init.sh').read_text()
demo=(work/'part2/demo.sh').read_text()
for mode in ['normal','maintenance','noaudio','managed']:
    target=base/'out'/mode
    target.mkdir(exist_ok=True)
    sig='''#!/bin/sh
echo '[B15] virtio, preassembled /config and /customer, memory-only /userdata'
mount -t tmpfs tmpfs /userdata
mkdir -p /dev/pts /userdata/cfg /userdata/vdsp /userdata/etc/default/data /userdata/etc/user/data
mkdir -p /userdata/etc/default/cert/client/custom
'''+orig[orig.index('mkdir -p /var/log'):]
    app='''#!/bin/sh
echo '[B15] virtio NIC as br0, no hardware bridge'
ifconfig lo 127.0.0.1
ip link set eth0 name br0
ifconfig br0 192.168.1.179 netmask 255.255.255.0 up || ifconfig eth0 192.168.1.179 netmask 255.255.255.0 up

'''+demo[demo.index('if [ -f /customer/share/etc/default_sys_config.txt'):]
    if mode in ('noaudio','managed'): app=app.replace('ip link set eth0 name br0','/lab/rename_nic')
    if mode in ('normal','noaudio','managed'):
        app=app.replace('./I10V &','LD_PRELOAD=/lab/audio.so ./I10V &')
    else:
        app=app[:app.index('echo 0 > /var/run/postdetect')]+"""echo '[B15] simulating maintenance key at boot'
echo 1 > /var/run/postdetect
"""+app[app.index('keyValue='):]
    with (target/'changes.diff').open('w') as fd:
        for name,before,after in [('sigmastar_init.sh',orig,sig),('demo.sh',demo,app)]:
            (target/name).write_text(after)
            fd.writelines(difflib.unified_diff(before.splitlines(True),after.splitlines(True),
                                      'stock/'+name,mode+'/'+name))
