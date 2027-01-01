# Replaces the call that converts an item's info text: r3 = destination, r4 = UTF-8 text.
    .text
    .globl stub
stub:
    mflr 0
    std 0,16(1)
    stdu 1,-800(1)
    std 3,128(1)
    mr 5,4
    addi 4,1,160
    li 6,600
    bl 1f
    .macro S size:req, t:vararg
9:  .asciz \t
    .org 9b+\size
    .endm
    S 12, "cpu_temp"
    S 12, "rsx_temp"
    S 12, "fan"
    S 12, "hdd_free"
    S 16, "/dev_hdd0"
    S 4,  "--"
    S 40, "/dev_hdd0/vsh/xmb_ext/settings.txt"
    S 8, "unit"
1:  mflr 3
    bl values
    clrldi 4,3,32
    ld 3,128(1)
    .globl tail
tail: bl tail                      # Sony's function; the text is in our frame, so the frame must stay until it returns
    addi 1,1,800
    ld 0,16(1)
    mtlr 0
    blr
