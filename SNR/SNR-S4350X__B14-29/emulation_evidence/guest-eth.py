"""Guest-only stand-in for eth1, unattached to any external network."""
import fcntl, os, struct, time
fd = os.open('/dev/net/tun', os.O_RDWR)
fcntl.ioctl(fd, 0x400454ca, struct.pack('16sH22x', b'eth1', 0x1002))
print('B14-29: isolated TAP eth1 in guest only', flush=True)
time.sleep(240)
