// Serial-only diagnostics for a big-endian MIPS Linux guest.
package main

import (
	"encoding/hex"
	"fmt"
	"net"
	"os"
	"path/filepath"
	"strconv"
	"strings"
)

func read(path string) string { b, _ := os.ReadFile(path); return string(b) }
func main() {
	fmt.Println("=== GUEST_STATE_BEGIN ===")
	fmt.Println("uptime", strings.TrimSpace(read("/proc/uptime")))
	owners := map[string]string{}
	procs, _ := filepath.Glob("/proc/[0-9]*")
	for _, p := range procs {
		name := filepath.Base(p) + "/" + strings.TrimSpace(read(p+"/comm"))
		if exe, e := os.Readlink(p + "/exe"); e == nil {
			fmt.Println("process", name, exe)
		}
		fds, _ := filepath.Glob(p + "/fd/*")
		for _, fd := range fds {
			link, e := os.Readlink(fd)
			if e == nil && strings.HasPrefix(link, "socket:[") {
				n := strings.TrimSuffix(strings.TrimPrefix(link, "socket:["), "]")
				owners[n] = strings.TrimSpace(owners[n] + " " + name)
			}
		}
	}
	for _, proto := range []string{"tcp", "tcp6", "udp", "udp6"} {
		path := "/proc/net/" + proto
		content := read(path)
		if content == "" {
			continue
		}
		fmt.Print(path, "\n", content)
		for _, line := range strings.Split(content, "\n") {
			f := strings.Fields(line)
			if len(f) < 10 || f[0] == "sl" {
				continue
			}
			if strings.HasPrefix(proto, "tcp") && f[3] != "0A" {
				continue
			}
			pair := strings.Split(f[1], ":")
			if len(pair) != 2 {
				continue
			}
			addr, e := hex.DecodeString(pair[0])
			if e != nil {
				continue
			}
			port, _ := strconv.ParseUint(pair[1], 16, 16)
			kind := "TCP_LISTEN"
			if strings.HasPrefix(proto, "udp") {
				kind = "UDP_SOCKET"
			}
			fmt.Printf("%s %s %s state=%s inode=%s owner=%s\n", kind, proto, net.JoinHostPort(net.IP(addr).String(), strconv.Itoa(int(port))), f[3], f[9], owners[f[9]])
		}
	}
	fmt.Print("/proc/net/dev\n", read("/proc/net/dev"))
	fmt.Println("=== GUEST_STATE_END ===")
}
