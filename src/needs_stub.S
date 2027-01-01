# Replaces the lookup of "key" where explore reads the attributes of an <Item> or <Query>: r3 = attributes, r4 = name, r5 = its length.
    .text
    .globl stub
stub:
    mflr 0
    std 0,16(1)
    stdu 1,-208(1)
    std 3,128(1)
    std 4,136(1)
    std 5,144(1)
    bl 1f
    .macro S size:req, t:vararg
9:  .asciz \t
    .org 9b+\size
    .endm
names:
    S 16, "hdmi"
    S 16, "wifi"
    S 16, "ms"
    S 16, "sd"
    S 16, "cf"
    S 16, "hdmi_control"
    S 16, "nor"
    S 16, "nand"
    S 16, "fat"
    S 16, "slim"
    S 16, "superslim"
    S 16, "tool"
    S 16, "dex"
    S 16, "japan"
    S 16, "usa"
    S 16, "europe"
    S 16, "korea"
    S 16, "uk"
    S 16, "mexico"
    S 16, "australia"
    S 16, "southasia"
    S 16, "taiwan"
    S 16, "russia"
    S 16, "china"
    S 16, "hongkong"
    S 16, "brazil"
    S 16, "cex"
    S 16, "arcade"
word:
    S 8,  "needs"
1:  mflr 4
    std 4,152(1)
    addi 4,4,word-names
    clrldi 4,4,32
    li 5,5
    .globl attr
attr: bl attr                       # Sony's lookup: the attribute or 0, its text at +20
    clrldi. 3,3,32
    beq 2f
    lwz 4,20(3)
    cmpwi 4,0
    beq 2f
    ld 3,152(1)
    bl needs
    cmpwi 3,0
    bne 2f
    addi 1,1,208                    # not here: leave Sony's function with "fine", nothing is added to the list
    li 31,0
    .globl drop
drop: b drop
2:  ld 3,128(1)
    ld 4,136(1)
    ld 5,144(1)
    addi 1,1,208
    ld 0,16(1)
    mtlr 0
    .globl tail
tail: b tail
    .globl far
far:                                # r3 = code, r4 = its TOC, r5 = argument
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 2,40(1)
    mtctr 3
    mr 2,4
    mr 3,5
    bctrl
    ld 2,40(1)
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    blr
