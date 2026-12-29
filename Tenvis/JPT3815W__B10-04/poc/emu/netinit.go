// Minimal initramfs helper for the Malta NIC in this guest: load mii + pcnet32 and rename eth0 to
// eth2 (the interface name the vendor scripts configure).
package main

import (
	"fmt"
	"os"
	"runtime"
	"syscall"
	"unsafe"
)

func main() {
	for _, name := range []string{"/lab/mii.ko", "/lab/pcnet32.ko"} {
		b, err := os.ReadFile(name)
		if err != nil {
			panic(err)
		}
		zero := byte(0)
		_, _, code := syscall.Syscall(syscall.SYS_INIT_MODULE, uintptr(unsafe.Pointer(&b[0])), uintptr(len(b)), uintptr(unsafe.Pointer(&zero)))
		runtime.KeepAlive(b)
		fmt.Println("init_module", name, code)
	}
	fd, err := syscall.Socket(syscall.AF_INET, syscall.SOCK_DGRAM, 0)
	if err != nil {
		panic(err)
	}
	defer syscall.Close(fd)
	var req [40]byte
	copy(req[:], "eth0")
	copy(req[16:], "eth2")
	_, _, code := syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), syscall.SIOCSIFNAME, uintptr(unsafe.Pointer(&req[0])))
	fmt.Println("eth0 -> eth2", code)
}
