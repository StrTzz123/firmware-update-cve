import pathlib,struct,capstone
d = pathlib.Path('_work/unpacked/MB4S.bin').read_bytes()
base = 0x20000000
entry = struct.unpack_from('<I',d,32)[0]
arm = capstone.Cs(capstone.CS_ARCH_ARM,capstone.CS_MODE_ARM)
print('No ELF header. Interpreting ARM LE exception table and startup at inferred RAM base %#x.' % base)
for start,end in [(base,base+32), (entry,entry+0x4c),(0x204bf4b0,0x204bf4d4),(0x20340c40,0x20340cbc)]:
    for i in arm.disasm(d[start-base:end-base],start):
        print('%#010x  %-8s  %-8s %s' % (i.address,i.bytes.hex(),i.mnemonic,i.op_str))
    print()
print('Reset at offset 0x20: %#x. Stack pointers IRQ/FIQ/SYS: %s' % (entry, ', '.join(hex(i) for i in struct.unpack_from('<3I',d,0x4bf49c))))
print('Signature counts (uncompressed MB4S.bin):')
for s in [b'\x7fELF',b'hsqs',b'sqsh',b'UBI#',b'070701',b'/sbin/init',b'/bin/sh',b'Linux version ',b'\x27\x05\x19\x56',b'MFG:TSC;CMD:TSPL2;',b'<html>',b'<HTML>',b'HTTP/1.']:
    print(repr(s), d.count(s))
