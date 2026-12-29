# -*- coding: utf-8 -*-
# "System -> Upgrade" upload stage of the Web UI, replayed with the vendor's own interpreter and
# the unmodified vendor modules (sys_info_api.validate_upgrade_file / system_task_upgrade).
# Mirrors web_ui/modules/system.py:642-698 (upgrade_system) and
# web_ui/modules/scripts/system/ws_system_scripts.py:300-313, 350-365.
import os, subprocess, sys
from wg_wsc import sys_info_api
from wg_system import dpkg_utils


def log(msg, *args, **kw):                      # same calling convention as the Web UI logger
    if args:
        msg = msg % args
    msg = msg.strip()
    sys.stdout.write('    [webui log] %s\n' % (msg[:96] + ' ...' if len(msg) > 99 else msg))


for upload in sys.argv[1:]:
    sys.stdout.write('\n--- uploaded file: %s\n' % upload)
    sys.stdout.write('file(1)                    : %s\n' % subprocess.check_output(['file', upload]).strip())
    ptype = dpkg_utils.get_package_type(upload)
    sys.stdout.write('dpkg_utils.get_package_type: %s\n' % ptype)
    if ptype != dpkg_utils.DEB_PACKAGE:
        sys.stdout.write('validate_upgrade_file      : (not a .deb, skipped)\n')
        continue
    err = sys_info_api.validate_upgrade_file(upload, log)      # None == accepted
    sys.stdout.write('validate_upgrade_file      : %r\n' % (err,))
    if err:
        os.remove(upload)                                       # system.py:676-679
        sys.stdout.write('=> REJECTED by the Web UI, upload deleted, no task created\n')
    else:
        task = sys_info_api.system_task_upgrade('poc-uuid-%s' % os.path.basename(upload)[7:12], upload, log)
        path = os.path.join(sys_info_api.TASK_REQ_PATH, task)
        sys.stdout.write('=> ACCEPTED, task request written: %s\n%s\n' % (path, open(path).read()))
