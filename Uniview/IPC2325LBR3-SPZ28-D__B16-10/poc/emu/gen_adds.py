#!/usr/bin/env python3
"""Write the two adds.json files consumed by make_initramfs.py and the cloud-path zip.

usage: python3 -I gen_adds.py <report_dir> <work_dir>
"""
import json
import sys
import zipfile
from pathlib import Path

R, W = Path(sys.argv[1]), Path(sys.argv[2])
G, pkg = R / 'poc/emu/guest', W / 'pkg'
mods = Path.home() / 'datasets/kernels/arm_virt/modules'

# what the cloud would hand to sdk_update: a store-mode zip (the firmware's own outer
# container is store-mode as well, and update_move only parses "ZipFile[StoreMode]")
cloud = W / 'cloud' / 'B16-10'      # URL path used by the PoC: http://<cloud>/B16-10/<file>
cloud.mkdir(parents=True, exist_ok=True)
zip_path = cloud / 'update_http.zip'
with zipfile.ZipFile(zip_path, 'w', compression=zipfile.ZIP_STORED) as z:
    z.write(pkg / 'VERSION.forged', 'VERSION')
    z.write(pkg / 'Program.tampered.bin', 'program.bin')
    z.write(pkg / 'uimage.bin', 'uimage.bin')
# control for the updater's own "-http" transfer mode: tampered image, vendor (stale) VERSION
with zipfile.ZipFile(cloud / 'update_stale.zip', 'w', compression=zipfile.ZIP_STORED) as z:
    z.write(pkg / 'VERSION.vendor', 'VERSION')
    z.write(pkg / 'Program.tampered.bin', 'program.bin')
    z.write(pkg / 'uimage.bin', 'uimage.bin')

files = {
    'lab/init': [str(G / 'init.sh'), '0755'],
    'lab/poc.sh': [str(G / 'poc.sh'), '0755'],
    'lab/bin/reboot': [str(G / 'reboot.sh'), '0755'],
    'etc/hosts': [str(G / 'hosts'), '0644'],          # firmware image has no /etc/hosts
    'lab/pkg/VERSION.vendor': [str(pkg / 'VERSION.vendor'), '0644'],
    'lab/pkg/VERSION.forged': [str(pkg / 'VERSION.forged'), '0644'],
    'lab/pkg/program.vendor.bin': [str(pkg / 'program.vendor.bin'), '0644'],
    'lab/pkg/program.tampered.bin': [str(pkg / 'Program.tampered.bin'), '0644'],
    'lab/pkg/uimage.bin': [str(pkg / 'uimage.bin'), '0644'],
    'lab/pkg/update_http.zip': [str(zip_path), '0644'],
}
for m in ('virtio_mmio', 'failover', 'net_failover', 'virtio_net'):
    files['lab/' + m + '.ko'] = [str(mods / (m + '.ko')), '0644']
(W / 'adds_poc.json').write_text(json.dumps({'files': files, 'inittab_append': '\n::once:/lab/poc.sh\n'}))
files2 = {'lab/init': [str(G / 'init.sh'), '0755'], 'lab/poc_boot.sh': [str(G / 'poc_boot.sh'), '0755']}
(W / 'adds_boot.json').write_text(json.dumps({'files': files2, 'inittab_append': '\n::once:/lab/poc_boot.sh\n'}))
print('adds written;', zip_path, zip_path.stat().st_size, 'bytes')
