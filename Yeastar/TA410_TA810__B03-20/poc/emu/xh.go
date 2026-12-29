// xh: static x86-64 trampoline for the B14-04 emulation jail (Level 2, qemu-arm user mode).
//
// The container has no binfmt_misc, so the host kernel cannot exec the ARM vendor binaries that the
// vendor shell spawns (execve -> ENOEXEC). In the scratch copy of the vendor rootfs every vendor
// executable is therefore fronted by a symlink to this program, which re-enters qemu-arm on the
// UNMODIFIED vendor binary (the byte-identical file only lives under /emu/real/<path>).
//
// It also implements the two device-only operations that an unprivileged container cannot perform:
//   mount -o loop <squashfs image> <dir>  -> bind mount of the host unsquashfs extraction of that
//                                            very image file (sha256 checked against the record
//                                            written when the image was extracted)
//   umount <dir>                          -> real umount (the bind mount lives in the private
//                                            mount namespace of the jail)
//   losetup -d ...                        -> no-op (there is no loop device in the container)
package main

import (
	"crypto/sha256"
	"encoding/hex"
	"fmt"
	"io"
	"os"
	"path/filepath"
	"strings"
	"syscall"
)

const (
	qemu    = "/emu/qemu-arm"
	busybox = "/bin/busybox-arm"
)

func fatal(format string, a ...interface{}) {
	fmt.Fprintf(os.Stderr, "xh: "+format+"\n", a...)
	os.Exit(126)
}

func main() {
	a := os.Args
	name := filepath.Base(a[0])
	switch name {
	case "mount":
		doMount(a[1:])
		return
	case "umount":
		doUmount(a[1:])
		return
	case "losetup":
		os.Exit(0)
	}

	kind, real := resolve(a[0])
	var guest []string
	if kind == "elf" {
		// vendor ELF: the program gets the argv[0] the caller asked for
		guest = []string{qemu, "-L", "/", "-0", a[0], real}
	} else {
		// busybox applet: "busybox <applet> args" (busybox dispatches on its own argv[1])
		guest = []string{qemu, "-L", "/", busybox, name}
	}
	guest = append(guest, a[1:]...)
	if err := syscall.Exec(qemu, guest, os.Environ()); err != nil {
		fatal("exec %v: %v", guest, err)
	}
}

// resolve maps the name through which the caller referenced the executable (shebang interpreter
// path, PATH command or explicit path) to the fronted vendor file inside the jail.
func resolve(arg0 string) (kind, real string) {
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
				cands = append(cands, filepath.Clean(d)+"/"+filepath.Base(arg0))
			}
		}
		cands = append(cands, "/bin/", "/sbin/", "/usr/bin/", "/usr/sbin/")
		for i, d := range cands {
			cands[i] = d + filepath.Base(arg0)
		}
	}
	for _, p := range cands {
		if _, err := os.Stat("/emu/real" + p); err == nil {
			return "elf", "/emu/real" + p
		}
		if _, err := os.Stat("/emu/busybox" + p); err == nil {
			return "applet", ""
		}
	}
	fatal("%s is not a fronted vendor executable", arg0)
	return "", ""
}

func doMount(a []string) {
	loop := false
	var img, tgt string
	for i := 0; i < len(a); i++ {
		x := a[i]
		switch {
		case x == "-o" && i+1 < len(a):
			if strings.Contains(a[i+1], "loop") {
				loop = true
			}
			i++
		case strings.HasPrefix(x, "-o"):
			if strings.Contains(x[2:], "loop") {
				loop = true
			}
		case strings.HasPrefix(x, "-"):
		default:
			if img == "" {
				img = x
			} else {
				tgt = x
			}
		}
	}
	if !loop || img == "" || tgt == "" {
		fmt.Fprintf(os.Stderr, "xh mount shim: unsupported mount call: %v\n", a)
		os.Exit(32)
	}
	base := strings.TrimSuffix(filepath.Base(img), ".bin")
	src := "/emu/mnt/" + base
	f, err := os.Open(img)
	if err != nil {
		fmt.Fprintf(os.Stderr, "xh mount shim: %v\n", err)
		os.Exit(32)
	}
	h := sha256.New()
	if _, err := io.Copy(h, f); err != nil {
		fmt.Fprintf(os.Stderr, "xh mount shim: read %s: %v\n", img, err)
		os.Exit(32)
	}
	f.Close()
	got := hex.EncodeToString(h.Sum(nil))
	want, err := os.ReadFile(src + ".sha256")
	if err != nil || strings.TrimSpace(string(want)) != got {
		fmt.Fprintf(os.Stderr, "xh mount shim: %s (sha256 %s) does not match the extraction record of %s\n", img, got, src)
		os.Exit(32)
	}
	if err := syscall.Mount(src, tgt, "", syscall.MS_BIND, ""); err != nil {
		fmt.Fprintf(os.Stderr, "xh mount shim: bind %s on %s: %v\n", src, tgt, err)
		os.Exit(32)
	}
	fmt.Printf("[xh mount shim] mount -o loop %s %s\n", img, tgt)
	fmt.Printf("[xh mount shim]   => bind mount of %s, the host unsquashfs extraction of that image file\n", src)
	fmt.Printf("[xh mount shim]   sha256(%s) = %s  [equals the extraction record]\n", filepath.Base(img), got)
	os.Exit(0)
}

func doUmount(a []string) {
	var tgt string
	for _, x := range a {
		if !strings.HasPrefix(x, "-") {
			tgt = x
		}
	}
	if tgt == "" {
		os.Exit(1)
	}
	if err := syscall.Unmount(tgt, 0); err != nil {
		fmt.Fprintf(os.Stderr, "xh umount shim: %s: %v\n", tgt, err)
		os.Exit(1)
	}
	fmt.Printf("[xh mount shim] umount %s\n", tgt)
	os.Exit(0)
}
