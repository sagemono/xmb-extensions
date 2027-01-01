# Replaces the allocation of the in-game XMB's state object: r3 = new size. Clears what lies behind Sony's 0x1030 bytes (our saved position).
    .text
    .globl stub
stub:
    mflr 0
    std 0,16(1)
    stdu 1,-128(1)
    std 3,112(1)
    .globl tail
tail: bl tail                      # Sony's allocator
    cmpwi 7,3,0
    beq 7,2f
    ld 9,112(1)
    li 0,0
1:  addi 9,9,-4
    stwx 0,3,9
    cmpwi 7,9,0x1030
    bgt 7,1b
2:  addi 1,1,128
    ld 0,16(1)
    mtlr 0
    blr
