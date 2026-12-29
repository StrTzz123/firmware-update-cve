"""Read-only partition and filesystem probe for the sample and sector-aligned payloads."""
import ctypes as ct
import os, sys
from collections import Counter

lib = ct.CDLL('libblkid.so.1')
pointer, off_t, integer, string = ct.c_void_p, ct.c_int64, ct.c_int, ct.c_char_p
def bind(symbol, result, *args):
    f = getattr(lib, 'blkid_' + symbol)
    f.restype, f.argtypes = result, list(args)
    return f
new = bind('new_probe', pointer)
free = bind('free_probe', None, pointer)
device = bind('probe_set_device', integer, pointer, integer, off_t, off_t)
superblocks = bind('probe_enable_superblocks', integer, pointer, integer)
partitions = bind('probe_enable_partitions', integer, pointer, integer)
probe = bind('do_safeprobe', integer, pointer)
lookup = bind('probe_lookup_value', integer, pointer, string, ct.POINTER(string), ct.POINTER(ct.c_size_t))
results = Counter()
with open(sys.argv[1], 'rb') as f:
    length=os.fstat(f.fileno()).st_size
    print('bytes:', length, 'remainder after full 512-byte sectors:', length % 512)
    print('MBR signature:', f.read(512)[510:512]==b'\x55\xaa', 'GPT header at LBA 1:', f.read(8)==b'EFI PART')
    for offset in range(0,length-511,512):
        p = new()
        if not p:
            raise MemoryError()
        try:
            if device(p,f.fileno(),offset,length-offset) or superblocks(p,1) or partitions(p,1):
                raise RuntimeError('Failed to configure libblkid')
            rc = probe(p)
            results[rc]+=1
            if rc != 1:
                print('offset',hex(offset),'rc',rc,end=' ')
                for key in [b'TYPE',b'PTTYPE',b'USAGE']:
                    val=string()
                    if lookup(p,key,ct.byref(val),None)==0:
                        print(key.decode(), val.value, end=' ')
                print()
        finally:
            free(p)
print('libblkid safeprobe counts (0 = found, 1 = none, -2 = ambiguous, -1 = error):',dict(results))
