<!-- CPSC 313 | Computer Hardware and Operating Systems | question -->
Virtual memory & page tables

Each process sees its own virtual address space. MMU translates VA → PA using the page table.
4 KB pages → 12-bit page offset. VA = VPN | offset.
Page table entry: valid bit, PPN, permission bits (R/W/X).
Example: 32-bit VA, 4 KB pages → 20-bit VPN → 2^20 PTEs × 4 B = 4 MB per process (!) → multi-level page tables
VA 0x00403A7C → VPN 0x00403, offset 0xA7C. if PTE[0x403] = PPN 0x1F2 → PA 0x1F2A7C
Page fault: valid = 0 → OS loads page from disk, updates PTE, restarts instruction.
TLB = small cache of recent translations, hit ~1 cycle; miss → walk the page table.
