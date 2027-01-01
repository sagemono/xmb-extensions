# Sony's Internet Search plugin as a keyboard for others. An action that starts with "xmb_" is followed (at +16) by four words from explore_plugin's edit():
# {longest text, title, start text, descriptor called with (1 = Enter, text)}. Internet Search itself is unchanged. var: 1 word, that address or 0.
    .text
    .globl stub
stub:
    .macro VAR r,n
    .globl hi\n
hi\n: lis \r,0
    .globl lo\n
lo\n: addi \r,\r,0
    clrldi \r,\r,32
    .endm
# instead of strcmp(action,"kensaku_google"): ours counts as equal
    .globl which
which:
    VAR 9,1
    li 0,0
    stw 0,0(9)
    lwz 0,0(3)
    xoris 0,0,0x786d
    cmplwi 0,0,0x625f
    .globl t_strcmp
    bne 9f
    addi 0,3,16
    stw 0,0(9)
    li 3,0
    blr
9:
t_strcmp: b t_strcmp
# instead of copying the keyboard's parameters (r3 = to, r4 = from): put ours in first
    .globl params
params:
    VAR 9,2
    lwz 9,0(9)
    cmpwi 0,9,0
    beq 9f
    clrldi 9,9,32
    lwz 0,0(9)
    stw 0,12(4)
    lwz 0,4(9)
    stw 0,20(4)
    lwz 0,8(9)
    stw 0,24(4)
9:
    .globl t_copy
t_copy: b t_copy
# instead of "stw r8,0x1894(r29)", kind of text for osk_plugin: 1 = search (magnifier, list of words searched before), 0 = any (pencil), as in the Settings. r0, r7, r9 and r10 are in use
    .globl kind
kind:
    VAR 11,5
    lwz 11,0(11)
    cmpwi 0,11,0
    beq 1f
    li 8,0
1:  stw 8,0x1894(29)
    blr
# instead of "li r3,0x180", how the XMB looks behind the keyboard (xmb_plugin 0x1003814): Internet Search pushes it back, the Settings only dim it (0x80). r9 and cr7 are in use
    .globl behind
behind:
    VAR 10,4
    lwz 10,0(10)
    li 3,0x180
    cmpwi 0,10,0
    beqlr
    li 3,0x80
    blr
# instead of Internet Search's "keyboard closed": tell explore_plugin, then do what Sony does after cancel (undim the XMB, unload)
    .globl closed
closed:
    VAR 9,3
    lwz 9,0(9)
    cmpwi 0,9,0
    beq 9f
    clrldi 9,9,32
    clrldi 4,4,32
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 2,40(1)
    lwz 9,12(9)
    clrldi 9,9,32
    lwz 0,0(9)
    lwz 2,4(9)
    mtctr 0
    bctrl
    ld 2,40(1)
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    li 3,0
    li 4,0
9:
    .globl t_closed
t_closed: b t_closed
