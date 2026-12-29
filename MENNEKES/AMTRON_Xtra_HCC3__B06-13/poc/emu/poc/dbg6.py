"""Stage 1e: read the PIN strings the firmware compares the request PIN against (after the three getters)."""
import threading, time
from common import Client
def run(ctx):
    c = Client(ctx, 'dbg6'); r = {}; rsp = ctx['rsp']
    BP = 0x0804484a          # after the three PIN getters filled sp[0..0x24)
    r['bp'] = rsp.bph(BP).decode('latin1')
    rsp.go(); res = {}
    def req():
        time.sleep(0.3)
        res['r'] = c.raw('GET', '/MHCP/1.1/QSInfo?Pin=12345678&Date=1700000000', ['Host: 192.168.0.100:25000', 'Accept: application/json'], timeout=12, tag='q1')
    th = threading.Thread(target=req); th.start()
    rsp.s.settimeout(8.0)
    try: r['stop'] = rsp._recv().decode('latin1')[:40]
    except Exception as e: r['stop'] = repr(e)
    regs = rsp.regs(); r['pc'] = '%08x' % regs[15]
    m = rsp.mem(regs[13], 0x24) or b''
    r['pin_buffers'] = [m[0:9].split(b'\x00')[0].decode('latin1'), m[9:18].split(b'\x00')[0].decode('latin1'), m[18:27].split(b'\x00')[0].decode('latin1')]
    r['pin_buf_raw'] = m.hex(' ')
    m1 = rsp.mem(regs[4], 0x60) or b''
    r['req_struct'] = m1.hex(' ')
    r['given_pin'] = m1[0x21:0x30].split(b'\x00')[0].decode('latin1')
    r['bp_clear'] = rsp.bph(BP, False).decode('latin1'); r['kill'] = rsp.cmd('D').decode('latin1')
    th.join(14); r['response'] = res['r'][0] if 'r' in res else 'none'
    return r
