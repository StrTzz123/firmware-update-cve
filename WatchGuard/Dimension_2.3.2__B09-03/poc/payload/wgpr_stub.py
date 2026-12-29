# -*- coding: utf-8 -*-
# Emulation stand-in for the WatchGuard product registry (wgpr.builtins, native libwgpr.so).
#
# The registry contents belong to the factory image, which is NOT part of the analyzed
# firmware artifact (an APT repository tarball that only carries the application .deb), so
# the native lookups return NULL in the emulated guest.  The vendor Python code itself is
# left byte-for-byte unmodified; only these two lookups are replaced, using the paths the
# vendor code passes in / hard-codes as defaults (sys_info_api.py, wg_system_task.py:139).
import os, sys
import wgpr

_ROOTS = {0: '/',
          1: '/opt/watchguard/dimension',          # WGPR_PATH_INSTALL
          2: '/etc/opt/watchguard/dimension',      # WGPR_PATH_SYSDATA
          9: '/var/opt/watchguard/dimension'}      # WGPR_PATH_SYSVARS
_INFO = {0: 'dimension',                # WGPR_INFO_PRODUCT_KEY (wgpr.py:54, value 0)
         1: 'WatchGuard Dimension',     # WGPR_INFO_PRODUCT_NAME
         2: '2.3.2',                    # WGPR_INFO_PRODUCT_VERSION
         3: '752514',                   # WGPR_INFO_PRODUCT_BUILD
         5: ''}                         # WGPR_INFO_PRODUCT_RELEASE_TAG


def _get_path(self, which, key=None, path=None):
    root = _ROOTS.get(which, '/var/opt/watchguard/dimension')
    p = path if path else key
    if p is None:                      # registry root itself
        return root
    if not p.startswith('/'):
        p = os.path.join(root, p)
    return p


def _get_info(self, which):
    return _INFO.get(which)


def _missing(self, name):
    def _f(*a, **k):
        sys.stderr.write('[wgpr_stub] registry builtin %s%r not modelled -> None\n' % (name, a))
        return None
    return _f


wgpr._builtins_wrapper.get_path = _get_path
wgpr._builtins_wrapper.get_info = _get_info
wgpr._builtins_wrapper.__getattr__ = _missing
