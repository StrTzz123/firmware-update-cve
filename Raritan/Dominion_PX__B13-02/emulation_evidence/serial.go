// Guest only. Keep PTY masters open with no host connection. Map guest socket inodes to processes.
package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"syscall"
	"time"
	"unsafe"
)

func main() {
	if len(os.Args) > 1 && os.Args[1] == "sockets" {
		fds, _ := filepath.Glob("/proc/[0-9]*/fd/*")
		for _, f := range fds {
			s, e := os.Readlink(f)
			if e != nil || !strings.HasPrefix(s, "socket:[") {
				continue
			}
			pid := strings.Split(f, "/")[2]
			n, _ := os.ReadFile("/proc/" + pid + "/comm")
			fmt.Printf("%s pid=%s comm=%s\n", s, pid, strings.TrimSpace(string(n)))
		}
		return
	}
	for i := 0; i < 100; i++ {
		if _, e := os.Stat("/dev/pts/ptmx"); e == nil {
			break
		}
		time.Sleep(100 * time.Millisecond)
	}
	for i := 0; i < 2; i++ {
		fd, e := syscall.Open("/dev/pts/ptmx", syscall.O_RDWR|syscall.O_NOCTTY, 0)
		if e != nil {
			fmt.Println("lab PTY", e)
			return
		}
		var id, unlock uint32
		_, _, err := syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), syscall.TIOCSPTLCK, uintptr(unsafe.Pointer(&unlock)))
		if err != 0 {
			fmt.Println("lab PTY", err)
			return
		}
		_, _, err = syscall.Syscall(syscall.SYS_IOCTL, uintptr(fd), syscall.TIOCGPTN, uintptr(unsafe.Pointer(&id)))
		if err != 0 {
			fmt.Println("lab PTY", err)
			return
		}
		p := fmt.Sprintf("/dev/ttyS%d", i)
		dst := fmt.Sprintf("/dev/pts/%d", id)
		os.Remove(p)
		fmt.Println("lab PTY", p, dst, os.Symlink(dst, p))
	}
	for {
		time.Sleep(time.Hour)
	}
}
