// ext2cat prints one file from an unmounted ext2 rev 0/1 image (read-only).
// Lab helper for B10-08: the substitute kernel has no loop device, so the vendor
// `mount -o loop bootfs.ext2 TestFirmware` cannot run; this exports /etc/model instead.
package main

import (
	"encoding/binary"
	"fmt"
	"os"
	"strings"
)

type ext2 struct {
	f      *os.File
	bs     uint64
	isz    uint64
	ipg    uint32
	gdtBlk uint64
}

func die(format string, a ...interface{}) {
	fmt.Fprintf(os.Stderr, "ext2cat: "+format+"\n", a...)
	os.Exit(1)
}

func openImg(path string) *ext2 {
	f, err := os.Open(path)
	if err != nil {
		die("%v", err)
	}
	sb := make([]byte, 1024)
	if _, err := f.ReadAt(sb, 1024); err != nil {
		die("superblock: %v", err)
	}
	if binary.LittleEndian.Uint16(sb[56:]) != 0xEF53 {
		die("not an ext2 image (bad magic)")
	}
	e := &ext2{f: f}
	e.bs = uint64(1024) << sb[24]
	e.ipg = binary.LittleEndian.Uint32(sb[40:])
	e.isz = 128
	if binary.LittleEndian.Uint32(sb[76:]) >= 1 {
		e.isz = uint64(binary.LittleEndian.Uint16(sb[88:]))
	}
	e.gdtBlk = uint64(binary.LittleEndian.Uint32(sb[20:])) + 1
	return e
}

// read returns n bytes at off; a short read at EOF is zero padded.
func (e *ext2) read(off, n uint64) []byte {
	b := make([]byte, n)
	e.f.ReadAt(b, int64(off))
	return b
}

func (e *ext2) block(n uint32) []byte { return e.read(uint64(n)*e.bs, e.bs) }

func (e *ext2) inode(n uint32) []byte {
	if n == 0 {
		die("inode 0")
	}
	i := uint64(n - 1)
	g := i / uint64(e.ipg)
	idx := i % uint64(e.ipg)
	gd := e.read(e.gdtBlk*e.bs+g*32, 32)
	table := binary.LittleEndian.Uint32(gd[8:])
	return e.read(uint64(table)*e.bs+idx*e.isz, e.isz)
}

// fileBlocks returns the data block numbers covering the file size (0 = sparse).
func (e *ext2) fileBlocks(ino []byte) []uint32 {
	size := binary.LittleEndian.Uint32(ino[4:])
	n := (uint64(size) + e.bs - 1) / e.bs
	ppb := e.bs / 4
	var out []uint32
	var walk func(blk uint32, level int)
	walk = func(blk uint32, level int) {
		if uint64(len(out)) >= n {
			return
		}
		if level == 0 {
			out = append(out, blk)
			return
		}
		if blk == 0 {
			count := uint64(1)
			for k := 0; k < level; k++ {
				count *= ppb
			}
			for k := uint64(0); k < count && uint64(len(out)) < n; k++ {
				out = append(out, 0)
			}
			return
		}
		data := e.block(blk)
		for k := 0; k < int(ppb); k++ {
			walk(binary.LittleEndian.Uint32(data[k*4:]), level-1)
			if uint64(len(out)) >= n {
				return
			}
		}
	}
	for d := 0; d < 12; d++ {
		walk(binary.LittleEndian.Uint32(ino[40+4*d:]), 0)
	}
	walk(binary.LittleEndian.Uint32(ino[40+48:]), 1)
	walk(binary.LittleEndian.Uint32(ino[40+52:]), 2)
	return out
}

func (e *ext2) lookup(dir uint32, name string) uint32 {
	for _, b := range e.fileBlocks(e.inode(dir)) {
		data := e.block(b)
		for off := 0; off+8 <= len(data); {
			in := binary.LittleEndian.Uint32(data[off:])
			rec := int(binary.LittleEndian.Uint16(data[off+4:]))
			nl := int(data[off+6])
			if rec < 8 || off+rec > len(data) || 8+nl > rec {
				break
			}
			if in != 0 && string(data[off+8:off+8+nl]) == name {
				return in
			}
			off += rec
		}
	}
	return 0
}

func main() {
	if len(os.Args) != 3 {
		die("usage: ext2cat <ext2 image> <path>")
	}
	e := openImg(os.Args[1])
	ino := uint32(2)
	for _, c := range strings.Split(strings.Trim(os.Args[2], "/"), "/") {
		if ino = e.lookup(ino, c); ino == 0 {
			die("%s: not found", os.Args[2])
		}
	}
	raw := e.inode(ino)
	if binary.LittleEndian.Uint16(raw)&0xF000 == 0x4000 {
		die("%s is a directory", os.Args[2])
	}
	size := uint64(binary.LittleEndian.Uint32(raw[4:]))
	for _, b := range e.fileBlocks(raw) {
		n := e.bs
		if size < n {
			n = size
		}
		if b != 0 {
			os.Stdout.Write(e.block(b)[:n])
		} else {
			os.Stdout.Write(make([]byte, n))
		}
		size -= n
	}
}
