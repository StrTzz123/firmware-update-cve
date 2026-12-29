"""Build a minimal Orange Pi PC (Allwinner H3) device tree for the Venus ARM kernel.

Same base DTB as the Codex boot record (emulation_evidence/h3-final.py); this variant
adds the first EHCI controller (QEMU 'orangepi-pc' MMIO 0x01c1a000, GIC SPI 72), so that
the unmodified vendor kernel + udev see a USB mass-storage stick like on the real device.

MMIO from the local QEMU info mtree dump (emulation_evidence/h3-machine.log). Binding and
IRQ references (Linux v5.10):
https://github.com/torvalds/linux/blob/v5.10/arch/arm/boot/dts/sunxi-h3-h5.dtsi
https://github.com/torvalds/linux/blob/v5.10/include/dt-bindings/clock/sun8i-h3-ccu.h
https://github.com/torvalds/linux/blob/v5.10/include/dt-bindings/reset/sun8i-h3-ccu.h
"""
import os, struct, sys
from pathlib import Path


def cells(*args):
    return struct.pack('>' + str(len(args)) + 'I', *args)


def padded(b):
    return b + bytes(-len(b) % 4)


names = bytearray()


def node(name, props, children=()):
    body = cells(1) + padded(name.encode() + b'\0')
    for key, value in props.items():
        k = key.encode() + b'\0'
        if k not in names:
            names.extend(k)
        if isinstance(value, str):
            value = value.encode() + b'\0'
        if isinstance(value, int):
            value = cells(value)
        if isinstance(value, tuple):
            value = cells(*value)
        body += cells(3, len(value), names.index(k)) + padded(value)
    return body + b''.join(children) + cells(2)


bus = {'#address-cells': 1, '#size-cells': 1}
md = {'#address-cells': 1, '#size-cells': 0}


def fixed(ref, name, hz):
    return node(name, {'compatible': 'fixed-clock', '#clock-cells': 0, 'phandle': ref,
                       'clock-frequency': hz, 'clock-output-names': name})


def uart(i):
    addr = 0x1c28000 + 0x400 * i
    return node(f'serial@{addr:x}', {'compatible': 'ns16550a', 'reg': (addr, 0x400), 'interrupts': (0, i, 4),
                                      'reg-io-width': 4, 'reg-shift': 2, 'clock-frequency': 24000000,
                                      'current-speed': 115200})


gic = node('interrupt-controller@1c81000',
           {'compatible': 'arm,gic-400',
            'reg': (0x1c81000, 0x1000, 0x1c82000, 0x2000, 0x1c84000, 0x2000, 0x1c86000, 0x2000),
            'phandle': 1, '#interrupt-cells': 3, 'interrupt-controller': b'', 'interrupts': (1, 9, 0xf04)})
ccu = node('clock@1c20000', {'compatible': 'allwinner,sun8i-h3-ccu', 'reg': (0x1c20000, 0x400),
                             'clocks': (2, 3), 'clock-names': 'hosc\0losc', '#clock-cells': 1,
                             '#reset-cells': 1, 'phandle': 4})
mmc = node('mmc@1c0f000', {**md, 'compatible': 'allwinner,sun7i-a20-mmc', 'reg': (0x1c0f000, 0x1000),
                           'interrupts': (0, 60, 4), 'clocks': (4, 22, 4, 71, 4, 72, 4, 73),
                           'clock-names': 'ahb\0mmc\0output\0sample', 'resets': (4, 7), 'reset-names': 'ahb',
                           'bus-width': 4, 'non-removable': b'', 'vmmc-supply': 5, 'max-frequency': 25000000})
# PoC addition: USB EHCI host controller 0 (QEMU type allwinner-sun8i-ehci = generic-ehci).
usb0 = node('usb@1c1a000', {'compatible': 'allwinner,sun8i-h3-ehci\0generic-ehci', 'reg': (0x1c1a000, 0x100),
                            'interrupts': (0, 72, 4)})
syscon = node('syscon@1c00000', {'compatible': 'allwinner,sun8i-h3-system-control\0syscon',
                                 'reg': (0x1c00000, 0x1000), 'phandle': 6})
phy = node('ethernet-phy@1', {'compatible': 'ethernet-phy-ieee802.3-c22', 'reg': 1, 'phandle': 8,
                              'clocks': (4, 67), 'resets': (4, 39)})
mux = node('mdio-mux', {**md, 'compatible': 'allwinner,sun8i-h3-mdio-mux', 'mdio-parent-bus': 7}, [
    node('mdio@1', {**md, 'compatible': 'allwinner,sun8i-h3-mdio-internal', 'reg': 1}, [phy]),
    node('mdio@2', {**md, 'reg': 2})])
mac = node('ethernet@1c30000',
           {'compatible': 'allwinner,sun8i-h3-emac', 'syscon': 6, 'reg': (0x1c30000, 0x10000),
            'interrupts': (0, 82, 4), 'interrupt-names': 'macirq', 'resets': (4, 12),
            'reset-names': 'stmmaceth', 'clocks': (4, 27), 'clock-names': 'stmmaceth', 'phy-handle': 8,
            'phy-mode': 'mii', 'local-mac-address': bytes.fromhex('525400020815')},
           [node('mdio', {**md, 'compatible': 'snps,dwmac-mdio', 'phandle': 7}), mux])
rtc = node('rtc@1f00000', {'compatible': 'allwinner,sun8i-h3-rtc', 'reg': (0x1f00000, 0x400),
                           'interrupts': (0, 40, 4, 0, 41, 4), '#clock-cells': 1, 'clocks': 3,
                           'clock-output-names': 'rtc-osc32k\0rtc-osc32k-out\0rtc-iosc'})
soc = node('soc', {**bus, 'compatible': 'simple-bus', 'ranges': b''},
           [gic, ccu, uart(0), uart(1), mmc, usb0, syscon, mac, rtc])
root = node('', {**bus, 'model': 'QEMU Orange Pi PC - B02-08 PoC', 'compatible': 'xunlong,orangepi-pc\0allwinner,sun8i-h3',
                 'interrupt-parent': 1}, [
    node('aliases', {'serial0': '/soc/serial@1c28000', 'serial1': '/soc/serial@1c28400',
                     'ethernet0': '/soc/ethernet@1c30000', 'mmc1': '/soc/mmc@1c0f000'}),
    node('chosen', {'stdout-path': 'serial0:115200n8'}),
    node('memory@40000000', {'device_type': 'memory', 'reg': (0x40000000, 0x40000000)}),
    node('cpus', md, [node('cpu@0', {'device_type': 'cpu', 'compatible': 'arm,cortex-a7', 'reg': 0})]),
    node('timer', {'compatible': 'arm,armv7-timer',
                   'interrupts': (1, 13, 0xf08, 1, 14, 0xf08, 1, 11, 0xf08, 1, 10, 0xf08),
                   'arm,cpu-registers-not-fw-configured': b''}),
    fixed(2, 'osc24M', 24000000), fixed(3, 'osc32k', 32768),
    node('vcc3v3', {'compatible': 'regulator-fixed', 'regulator-name': 'vcc3v3',
                    'regulator-min-microvolt': 3300000, 'regulator-max-microvolt': 3300000,
                    'regulator-always-on': b'', 'phandle': 5}),
    soc]) + cells(9)
header = cells(0xd00dfeed, 56 + len(root) + len(names), 56, 56 + len(root), 40, 17, 16, 0, len(names), len(root))
out = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get('W', '.') + '/h3-poc.dtb')
out.write_bytes(header + bytes(16) + root + names)
print('wrote', out, out.stat().st_size, 'bytes')
