"""Read just the ThreadX created list while paused. Offsets derived from 0x486418-0x4864c8."""
import re,struct
def snapshot(command,d):
    def words(a,n):
        assert 0<=a<0x10000000 and n<=36
        s=command('human-monitor-command',**{'command-line':f'xp /{n}wx {a:#x}'})
        return [int(x,16) for x in re.findall(r'0x[0-9a-fA-F]{8}',s)]
    with (d/'threads.tsv').open('w') as f:
        count,current,a=words(0x1ea15f4,3)
        print(f'# count={count} current={current:#010x} head={a:#010x}',file=f)
        print('TCB\tname\tpriority\tstate_raw\truns\tentry\tsaved_sp',file=f)
        seen=set()
        while 0<a<0x10000000 and a not in seen and len(seen)<min(count,512):
            seen.add(a)
            t=words(a,36)
            if len(t)<36 or t[0]!=0x54485244:break
            name='?'
            if 0<t[10]<0x0fffffe0:
                name=struct.pack('<8I',*words(t[10],8)).split(b'\0')[0].decode('ascii','replace')
            print(f'{a:08x}\t{name!r}\t{t[11]}\t{t[12]}\t{t[1]}\t{t[17]:08x}\t{t[2]:08x}',file=f)
            a=t[34]
