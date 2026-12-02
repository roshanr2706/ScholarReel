<!-- CPSC 313 | Computer Hardware and Operating Systems | problem -->
# Pipelining and data hazards (Y86 / five-stage pipeline)

- Five stages: Fetch (F), Decode (D), Execute (E), Memory (M), Writeback (W).
- Without pipelining each instruction takes all five stages before the next starts: 5 instructions take 25 cycles.
- With pipelining a new instruction starts every cycle: 5 instructions finish in 5 + 4 = 9 cycles. Throughput approaches one instruction per cycle.
- Latency of one instruction does not improve; throughput does.
- Data hazard: an instruction needs a register value that an earlier instruction has not written back yet.
  Example:
    irmovq $10, %rax
    addq %rax, %rbx
  addq reads %rax in Decode while irmovq is still in Execute.
- Fix 1, stalling: insert bubbles until the value is written. Costs cycles.
- Fix 2, forwarding (bypassing): send the value from the Execute or Memory stage output straight to Decode. No stall needed for most ALU results.
- Load-use hazard: mrmovq (%rdi), %rax followed by addq %rax, %rbx. The value only exists after Memory, so even with forwarding one bubble is needed.
- Common mistake: thinking pipelining makes each instruction faster. It overlaps instructions instead.
