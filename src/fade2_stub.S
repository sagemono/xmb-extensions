# Replaces a call that fills in an item: r3 = item, r4 = its widget. Afterwards the second line is invisible while the item is not selected
# (colour 0x58 = white with opacity 0, set the way Sony's code does it), so it goes away together with the title.
    .text
    .globl stub
stub:
    mflr 0
    std 0,16(1)
    stdu 1,-160(1)
    std 4,112(1)
    .globl tail
tail: bl tail                      # Sony's function
    ld 3,112(1)
    lis 0,0x3f80                   # 1.0
    stw 0,128(1)
    stw 0,132(1)
    stw 0,136(1)
    li 0,0
    stw 0,140(1)
    addi 5,1,128
    li 4,0x58
    lwz 9,0(3)
    lwz 9,0xb0(9)
    lwz 0,0(9)
    std 2,40(1)
    mtctr 0
    lwz 2,4(9)
    bctrl
    ld 2,40(1)
    addi 1,1,160
    ld 0,16(1)
    mtlr 0
    blr
