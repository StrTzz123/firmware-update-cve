// Guest-side RMCP+ / IPMI 2.0 credential probe for the lab VM (static, cross-compiled
// for ARMv7).  Lab use only: run inside the emulated Raritan PX against its own UDP/623.
//
//   /lab/rmcpprobe -target 127.0.0.1:623 -t 20s            full credential test list
//   /lab/rmcpprobe -target 192.168.77.10:623 -ping         presence ping only
//
// Per credential: Open Session Request (cipher suite 3) -> status, then RAKP Message 1
// whose auth code is HMAC-SHA1(K_UID(password, user), ...).  RAKP Message 2 status 0x00
// means the BMC accepted that user name / password.
package main

import (
	"crypto/hmac"
	"crypto/rand"
	"crypto/sha1"
	"encoding/binary"
	"encoding/hex"
	"flag"
	"fmt"
	"net"
	"time"
)

var timeout = 20 * time.Second

func hm(k, m []byte) []byte {
	h := hmac.New(sha1.New, k)
	h.Write(m)
	return h.Sum(nil)
}

type peer struct{ c net.Conn }

func dial(target string) (*peer, error) {
	c, err := net.DialTimeout("udp", target, 2*time.Second)
	if err != nil {
		return nil, err
	}
	return &peer{c}, nil
}

func (p *peer) xchg(cls, ptype byte, sid uint32, payload []byte, to time.Duration) ([]byte, error) {
	var pkt []byte
	if cls == 6 {
		pkt = append([]byte{6, 0, 0xff, 6}, payload...)
	} else {
		pkt = append([]byte{6, 0, 0xff, cls, 6, ptype, byte(len(payload))}, payload...) // RMCP+ pre-session
	}
	p.c.SetDeadline(time.Now().Add(to))
	if _, err := p.c.Write(pkt); err != nil {
		return nil, err
	}
	buf := make([]byte, 8192)
	n, err := p.c.Read(buf)
	if err != nil {
		return nil, err
	}
	return buf[:n], nil
}

func kuid(user, pass string) []byte {
	k := make([]byte, 16)
	copy(k, pass)
	return hm(k, []byte(user))
}

func kxInput(csid, msid uint32, crand, mrand, guid []byte, user string) []byte {
	u := []byte(user)
	in := make([]byte, 0, 64)
	var b [4]byte
	binary.BigEndian.PutUint32(b[:], csid)
	in = append(in, b[:]...)
	binary.BigEndian.PutUint32(b[:], msid)
	in = append(in, b[:]...)
	in = append(in, crand...)
	in = append(in, mrand...)
	in = append(in, guid...)
	in = append(in, 4, byte(len(u)))
	in = append(in, u...)
	return in
}

var r2status = map[byte]string{0x00: "no errors, credentials ACCEPTED", 0x01: "insufficient resources",
	0x02: "invalid session ID", 0x04: "invalid authentication algorithm", 0x06: "no matching cipher suite",
	0x0D: "unauthorized name", 0x0E: "unauthorized role or privilege level", 0x0F: "insufficient privilege level",
	0x11: "cannot validate name (no K_UID for this user)", 0x16: "cannot generate RAKP key"}

func openSession(p *peer, csid uint32, suite [3]byte) (status byte, msid uint32, raw []byte, err error) {
	pl := []byte{0, 4, 0, 0, 0, 0, 0, 0, suite[0], suite[1], suite[2]}
	binary.BigEndian.PutUint32(pl[5:9], csid)
	raw, err = p.xchg(7, 0x10, 0, pl, timeout)
	if err != nil {
		return
	}
	if len(raw) < 26 || (raw[5]&0x3f) != 0x11 {
		err = fmt.Errorf("unexpected reply")
		return
	}
	status = raw[11]
	msid = binary.BigEndian.Uint32(raw[19:23])
	return
}

func rakp1(p *peer, csid, msid uint32, user, pass string) (status byte, codeOk bool, raw []byte, err error) {
	crand := make([]byte, 16)
	rand.Read(crand)
	u := []byte(user)
	body := []byte{0, 0, 0, 0, 0}
	binary.BigEndian.PutUint32(body[1:5], msid)
	body = append(body, crand...)
	body = append(body, 4, byte(len(u)))
	body = append(body, u...)
	k := kuid(user, pass)
	raw, err = p.xchg(7, 0x12, 0, append(body, hm(k, kxInput(csid, msid, crand, make([]byte, 16), make([]byte, 16), user))...), timeout)
	if err != nil {
		return
	}
	if len(raw) < 10+58 || (raw[5]&0x3f) != 0x13 {
		err = fmt.Errorf("unexpected reply")
		return
	}
	pl := raw[10:]
	status = pl[1]
	codeOk = hmac.Equal(hm(k, kxInput(csid, msid, crand, pl[6:22], pl[22:38], user)), pl[38:58])
	return
}

func main() {
	target := flag.String("target", "127.0.0.1:623", "BMC UDP address")
	t := flag.Duration("t", 20*time.Second, "per-exchange timeout")
	pingOnly := flag.Bool("ping", false, "presence ping only")
	flag.Parse()
	timeout = *t
	fmt.Printf("[rmcp_probe_guest] %s  target %s\n", time.Now().UTC().Format("2006-01-02 15:04:05Z"), *target)
	p, err := dial(*target)
	if err != nil {
		fmt.Println("dial failed:", err)
		return
	}
	var d []byte
	ok := false
	for i := 1; i <= 8; i++ {
		d, err = p.xchg(6, 0, 0, []byte{0, 0, 0x11, 0xbe, 0x80, 0, 0, 0x81}, 15*time.Second)
		if err == nil && len(d) >= 12 && d[0] == 6 && d[3] == 6 && d[8] == 0x40 {
			ok = true
			break
		}
		fmt.Printf("  ASF presence ping: no pong within 15s (attempt %d/8)\n", i)
	}
	if !ok {
		fmt.Println("ASF presence ping -> NO PONG")
		return
	}
	fmt.Printf("ASF presence ping -> presence pong %s (IPMI 2.0/RMCP+ supported: %v)\n", hex.EncodeToString(d), d[11]&0x40 != 0)
	if *pingOnly {
		return
	}
	for _, c := range [][2]string{{"admin", "admin"}, {"admin", "wrong-password"}, {"admin", "raritan"},
		{"operator", "operator"}, {"", ""}, {"user", "user"}} {
		user, pass := c[0], c[1]
		csid := make([]byte, 4)
		rand.Read(csid)
		st, msid, _, err := openSession(p, binary.BigEndian.Uint32(csid), [3]byte{1, 1, 1})
		if err != nil {
			fmt.Printf("[RMCP+] user='%s' password='%s': Open Session: %v\n", user, pass, err)
			continue
		}
		fmt.Printf("[RMCP+] user='%s' password='%s': Open Session Response status=0x%02x", user, pass, st)
		if st != 0 {
			fmt.Println(" (rejected)")
			continue
		}
		st2, codeOk, _, err := rakp1(p, binary.BigEndian.Uint32(csid), msid, user, pass)
		if err != nil {
			fmt.Printf("; RAKP 1: %v\n", err)
			continue
		}
		txt, found := r2status[st2]
		if !found {
			txt = "other error"
		}
		fmt.Printf("; RAKP Message 2 status=0x%02x (%s); RAKP2 auth code matches K_UID: %v\n", st2, txt, codeOk)
	}
	st, _, _, err := openSession(p, 0x11223344, [3]byte{0, 0, 0})
	if err != nil {
		fmt.Printf("[cipher suite 0] Open Session: %v\n", err)
	} else {
		fmt.Printf("[cipher suite 0 (no auth/integrity/confidentiality)] Open Session Response status=0x%02x (%s)\n", st,
			map[bool]string{true: "ACCEPTED", false: "rejected"}[st == 0])
	}
}
