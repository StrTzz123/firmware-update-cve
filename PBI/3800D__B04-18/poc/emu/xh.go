// xh: static x86-64 trampoline for the B04-18 (PBI 3800D) Level-2 jail (qemu-sh4 user mode).
//
// Adapted from cve_reports/Teradek/Cube__B14-04/poc/emu/xh.go. The host has no binfmt_misc and
// qemu-sh4 10.2.1 does not re-enter itself on a guest execve (ENOEXEC), so the SH4 shell of the
// jail (Debian sh4 BusyBox, standing in for the device BusyBox) cannot exec anything directly.
// Inside the jail every executable path the scripts use is a symlink to this program, which
// execs qemu-sh4 on the byte-identical guest ELF (the only one: /emu/real/bin/busybox).
package main

import (
	"fmt"
	"os"
	"path/filepath"
	"syscall"
)

const (
	qemu     = "/emu/qemu-sh4"
	busybox  = "/emu/real/bin/busybox"
	realRoot = "/emu/real"
)

func fatal(format string, a ...interface{}) {
	fmt.Fprintf(os.Stderr, "xh: "+format+"\n", a...)
	os.Exit(126)
}

func main() {
	a := os.Args
	name := filepath.Base(a[0])
	var guest []string
	real := ""
	if a0 := a[0]; len(a0) > 0 && a0[0] == '/' {
		// explicit path or shebang interpreter: fronted guest ELF?
		r := filepath.Join(realRoot, filepath.Clean(a0))
		if st, err := os.Stat(r); err == nil && !st.IsDir() {
			real = r
		}
	}
	if real != "" {
		// vendor ELF: the program gets the argv[0] the caller asked for
		guest = []string{qemu, "-0", a[0], real}
	} else {
		// busybox applet ("tar", "/bin/tar", "/bin/sh" ...): "busybox <applet> args"
		guest = []string{qemu, busybox, name}
	}
	guest = append(guest, a[1:]...)
	if err := syscall.Exec(qemu, guest, os.Environ()); err != nil {
		fatal("exec %v: %v", guest, err)
	}
}
