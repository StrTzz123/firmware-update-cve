# poc/ — static re-verification scripts (read-only)

`bash poc/run_verification.sh [out_dir] [firmware.npk]` runs all steps; scratch files go
to `out_dir` (default `./_work/verify`). Requirements: `python3` (standard library plus
`cryptography`), `llvm-objdump` with ARM support, `file`.

| File | Purpose |
|---|---|
| `npk_tlv.py` | Parses the NPK TLV chain from offset 8 and extracts the SquashFS payload |
| `sqfs.py` | Minimal SquashFS 4.0 reader (struct + lzma), extracts `/nova/bin/installer` |
| `callgraph.py` | Direct-call graph from an `llvm-objdump -d` listing; reachability of `eddsa::verify@plt` |
| `verify_signature.py` | Offline Ed25519 check of the package signature plus two control tests |
| `installer_excerpts.asm` | Verbatim disassembly excerpts used for the report screenshots (line numbers) |

Nothing in the firmware is executed and the firmware file is not modified.
