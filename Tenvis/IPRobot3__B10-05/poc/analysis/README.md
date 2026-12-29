# Static-analysis helpers (capstone 5, run with `python3 -I <script> …`)

Used to locate and cite the addresses in the report; they take the extracted vendor ELF as argument
(`_unpack/ipc_server` from `../unzip_inner.py`, or `upgrade` from the application partition).

| Script | Use |
|---|---|
| `annot.py <elf> <start_vaddr> <end_vaddr>` | annotated ARM listing: PLT names, string literals (`; = 'text' @ 0x…`) |
| `xref.py <elf> <target_vaddr>…` | callers of functions (`bl`/`b`), stores to `[.., #0x2a8..0x2ab]` |
| `findins.py <elf> <start> <end> <text>…` | instructions whose text contains any of the given substrings |
| `funcstart.py <elf> <addr>` | nearest preceding `push {…, lr}` prologue |
| `strs.py <elf> <vaddr>…` / `words.py <elf> <vaddr> <n>` | C strings and words at an address |

The excerpts shown in the screenshots are in `../evidence/`.
