// Give the forwarded virtio NIC the firmware's expected LAN name in the guest.
// This does not implement a Linux bridge.
package main

import (
	"os"
	"syscall"
	"unsafe"
)

func main() {
	fd, err := syscall.Socket(syscall.AF_INET, syscall.SOCK_DGRAM, 0)
	if err != nil {
		panic(err)
	}
	defer syscall.Close(fd)
	mac, err := os.ReadFile("/sys/class/net/eth0/address")
	if err != nil {
		panic(err)
	}
	rename := func(old, next string) {
		var r [40]byte
		copy(r[:16], old)
		copy(r[16:], next)
		if _, _, errno := syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), syscall.SIOCSIFNAME, uintptr(unsafe.Pointer(&r))); errno != 0 {
			panic(errno)
		}
		println("[lab] renamed", old, "to", next)
	}
	if string(mac) == "52:54:00:16:15:01\n" {
		rename("eth0", "br0")
		rename("eth1", "eth0")
	} else {
		rename("eth1", "br0")
	}
}
