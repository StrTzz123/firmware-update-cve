// xh: static x86-64 trampoline for the B09-02 qemu-user jail (Level 2, qemu-arm user mode).
//
// The server has no binfmt_misc, so the host kernel cannot exec the ARM vendor binaries that a
// vendor program spawns through system() (execve -> ENOEXEC). In the scratch copy of the vendor
// rootfs every vendor executable is therefore fronted by a symlink to this program, which
// re-enters qemu-arm on the UNMODIFIED vendor binary (the byte-identical file lives under
// /emu/real/<path>). busybox applet links are run as "qemu-arm /bin/busybox <applet>".
package main

import (
	"fmt"
	"os"
	"path/filepath"
	"strings"
	"syscall"
)

const qemu = "/emu/qemu-arm"

func fatal(format string, a ...interface{}) {
	fmt.Fprintf(os.Stderr, "xh: "+format+"\n", a...)
	os.Exit(126)
}

// resolve maps the name through which the caller referenced the executable (shebang interpreter,
// PATH command or explicit path) to the fronted vendor file inside the jail.
func resolve(arg0 string) (real, applet string) {
	var cands []string
	if strings.ContainsRune(arg0, '/') {
		p := arg0
		if !filepath.IsAbs(p) {
			wd, err := os.Getwd()
			if err != nil {
				fatal("getwd: %v", err)
			}
			p = filepath.Join(wd, p)
		}
		cands = append(cands, filepath.Clean(p))
	} else {
		for _, d := range filepath.SplitList(os.Getenv("PATH")) {
			if d != "" {
				cands = append(cands, filepath.Clean(d)+"/"+arg0)
			}
		}
		cands = append(cands, "/bin/"+arg0, "/sbin/"+arg0, "/usr/bin/"+arg0, "/usr/sbin/"+arg0)
	}
	for _, p := range cands {
		if _, err := os.Stat("/emu/real" + p); err == nil {
			return "/emu/real" + p, ""
		}
		if _, err := os.Stat("/emu/busybox/" + filepath.Base(p)); err == nil {
			return "", filepath.Base(p)
		}
	}
	fatal("%s is not a fronted vendor executable", arg0)
	return "", ""
}

func main() {
	a := os.Args
	real, applet := resolve(a[0])
	var guest []string
	if applet == "" {
		guest = []string{qemu, "-L", "/", "-0", a[0], real} // vendor ELF keeps the argv[0] the caller asked for
	} else {
		guest = []string{qemu, "-L", "/", "/bin/busybox", applet}
	}
	guest = append(guest, a[1:]...)
	if err := syscall.Exec(qemu, guest, os.Environ()); err != nil {
		fatal("exec %v: %v", guest, err)
	}
}
