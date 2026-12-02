<!-- CPSC 313 | Computer Hardware and Operating Systems | surprising_number -->
Caches

- why: DRAM ~100 cycles, L1 ~4 cycles. locality: temporal (reuse soon) + spatial (neighbours)
- address split: tag | set index | block offset. 64 B blocks → 6 offset bits. 64 sets → 6 index bits. rest = tag
- direct mapped = 1 line per set; E-way set assoc = E lines per set; fully assoc = 1 set
- miss types: cold (compulsory), conflict, capacity
- AMAT = hit time + miss rate × miss penalty
  e.g. hit 4 cycles, miss rate 5%, penalty 100 cycles → AMAT = 4 + 0.05×100 = 9 cycles
  cut miss rate to 2% → 6 cycles
- write-back + write-allocate vs write-through + no-write-allocate
- stride-1 loops over arrays = great spatial locality; column-major traversal of row-major array = bad
