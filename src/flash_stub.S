# stub: runs once where our column's XML is loaded, then goes on to `tail`. hi/lo get the address of struct state (flash.h) by relocation.
# k_*: Sony's functions, with the 64-bit PowerPC ELFv1 frame they expect (callees may store arguments in the caller's frame).
    .text
    .globl stub
stub:
    mflr 0
    std 0,16(1)
    stdu 1,-192(1)
    std 3,128(1)
    std 4,136(1)
    std 5,144(1)
    std 6,152(1)
    std 7,160(1)
    std 8,168(1)
    .globl hi
hi: lis 3,0
    .globl lo
lo: addi 3,3,0
    clrldi 3,3,32
    bl add
    ld 3,128(1)
    ld 4,136(1)
    ld 5,144(1)
    ld 6,152(1)
    ld 7,160(1)
    ld 8,168(1)
    addi 1,1,192
    ld 0,16(1)
    mtlr 0
    .globl tail
tail: b tail
# entry of explore's text actions: ours or on to Sony's (tail2). r3 = text
    .globl act_stub
act_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 3,120(1)
    .globl hi2
hi2: lis 4,0
    .globl lo2
lo2: addi 4,4,0
    clrldi 4,4,32
    bl action
    cmpwi 3,0
    ld 3,120(1)
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    bnelr
    .globl tail2
tail2: b tail2
# button handler of the window. r3 = widget, r4 = event
    .globl key_stub
key_stub:
    .globl hi3
hi3: lis 5,0
    .globl lo3
lo3: addi 5,5,0
    clrldi 5,5,32
    clrldi 4,4,32
    b key
# Sony's Information Board item: shown_stub = "is it displayed" of the interface below, if_stub = lookup of that interface (state.iface), run_stub = its action, text_stub = text lookup
    .macro ST r,n
    .globl hi\n
hi\n: lis \r,0
    .globl lo\n
lo\n: addi \r,\r,0
    clrldi \r,\r,32
    .endm
    .globl shown_stub
shown_stub:
    ST 3,4
    b shown
    .globl if_stub
if_stub:
    ST 3,5
    addi 3,3,840                           # offset of state.iface
    blr
    .globl run_stub
run_stub:
    ST 5,6
    clrldi 3,3,32
    clrldi 4,4,32
    b run
    .globl text_stub
text_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 3,120(1)
    bl k_text
    ld 4,120(1)
    clrldi 4,4,32
    clrldi 3,3,32
    ST 5,7
    bl text
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    blr
# the player's "go to this address": r3 = player, r4 = address. Runs with explore's TOC through its descriptor
    .globl nav_stub
nav_stub:
    clrldi 4,4,32
    ST 5,8
    b nav
# selector items: menu_stub = build the side menu, open_stub = about to open it (r3 = item + 56), draw_stub = draw the item (r3 = item, r4 = widget), act2_stub = its plugin is loaded (r3 = item, r4 = plugin id),
# pick_stub = a menu entry's function: its descriptor's TOC word is the entry's number; fills the command {1 run the item's action, 3, number}
    .globl menu_stub
menu_stub:
    clrldi 3,3,32
    ST 4,9
    b menu
    .globl open_stub
open_stub:
    addi 3,3,-56
    clrldi 3,3,32
    clrldi 4,4,32
    ST 5,10
    b opened
    .globl draw_stub
draw_stub:
    clrldi 3,3,32
    clrldi 4,4,32
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 3,120(1)
    std 4,128(1)
    ST 5,11
    bl draw
    cmpwi 3,0
    ld 3,120(1)
    ld 4,128(1)
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    bnelr
    .globl tail3
tail3: b tail3
    .globl act2_stub
act2_stub:
    clrldi 3,3,32
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 3,120(1)
    std 4,128(1)
    ST 5,12
    bl act
    cmpwi 3,0
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    bgelr
    ld 3,-24(1)
    ld 4,-16(1)
    .globl tail4
tail4: b tail4
# no zoom for our lists of choices: clear_stub = some side menu is about to open (open_stub may set state.open_item, offset 6756, then), zoom_stub = instead of the call that gives the list its form under an open
# side menu (r3 = list, r4 = form)
    .globl clear_stub
clear_stub:
    ST 11,26
    li 0,0
    stw 0,6756(11)
    .globl tail8
tail8: b tail8
    .globl zoom_stub
zoom_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 3,120(1)
    std 4,128(1)
    bl k_state
    ld 3,120(1)
    ld 4,128(1)
    clrldi 3,3,32
    ST 5,27
    bl listed
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    blr
# the dark band behind the line (tex_opt_obi), about to be shown (r5 = 1): not for our lists of choices, the Settings menus have none
    .globl band_stub
band_stub:
    ST 11,28
    lwz 11,6756(11)
    cmpwi 11,0
    beq tail9
    li 5,0
    .globl tail9
tail9: b tail9
# places of a Settings page (laid() in flash_list.h). laid_stub = second instruction of explore's "lay out the column" (r3 = column; r9 is in use); flag_stub, top_stub = "ld rX,0(column)" for the
# parent lists and for the column icons: no "menu is open" (0x40) while it is our list of choices, so they stay where they are; arrow_stub: the same for the arrow (0.76 instead of 1.06);
# off_stub = "fsubs f27,f27,f0" for lists with another x number (r0) than 263: the arrow at 0.4 as in the Settings; place_stub = the call that tells vsh how many lines the menu has (r5 = how many lines lower it starts)
    .globl laid_stub
laid_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-160(1)
    std 3,120(1)
    std 4,128(1)
    std 9,136(1)
    clrldi 3,3,32
    ST 4,29
    bl laid
    ld 3,120(1)
    ld 4,128(1)
    ld 9,136(1)
    addi 1,1,160
    ld 0,16(1)
    mtlr 0
    .globl tail10
tail10: b tail10
    .globl flag_stub
flag_stub:
    ld 0,0(29)
    ST 11,30
    lwz 11,6756(11)
    cmpwi 11,0
    beqlr
    li 11,0x40
    andc 0,0,11
    blr
    .globl top_stub
top_stub:
    ld 11,0(9)
    cmpwi 30,0
    beqlr
    ST 12,31
    lwz 12,6756(12)
    cmpwi 12,0
    beqlr
    li 12,0x40
    andc 11,11,12
    blr
    .globl arrow_stub
arrow_stub:
    ST 11,32
    lwz 11,6756(11)
    cmpwi 11,0
    beq tail11
    lis 11,0x3f42
    ori 11,11,0x8f5c
    stw 11,-8(1)
    lfs 27,-8(1)
    .globl tail11
tail11: b tail11
    .globl off_stub
off_stub:
    cmpwi 0,257
    beq 1f
    fsubs 27,27,0
    blr
1:  lis 11,0x3eea
    ori 11,11,0x3d71
    stw 11,-8(1)
    lfs 27,-8(1)
    blr
    .globl place_stub
place_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 3,120(1)
    std 4,128(1)
    mr 4,5
    ST 3,33
    bl lines
    mr 5,3
    ld 3,120(1)
    ld 4,128(1)
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    .globl tail12
tail12: b tail12
# size_stub = the last call of the function that draws a line (0x108bcfc; r26 = item, r28 = widget): sized() in flash_list.h
    .globl size_stub
size_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 3,120(1)
    clrldi 3,26,32
    clrldi 4,28,32
    li 5,0
    bl sized
    ld 3,120(1)
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    .globl tail13
tail13: b tail13
# file_stub = the same function's first call for a picture file (0x108bd34; r28 = item, r30 = widget)
    .globl file_stub
file_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    std 3,120(1)
    std 4,128(1)
    std 5,136(1)
    clrldi 3,28,32
    clrldi 4,30,32
    li 5,1
    bl sized
    ld 3,120(1)
    ld 4,128(1)
    ld 5,136(1)
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    .globl tail14
tail14: b tail14
    .globl pick_stub
pick_stub:
    li 0,1
    stw 0,0(3)
    li 0,3
    stw 0,4(3)
    stw 2,8(3)
    blr
# the keyboard was closed: r3 = 1 Enter, r4 = the text
    .globl input_stub
input_stub:
    clrldi 4,4,32
    ST 5,13
    b entered
# job queue for the player: instead of "li r4,0" (= explore's general queue). state.queue is at 6404
    .globl queue_stub
queue_stub:
    ST 4,14
    lwz 4,6404(4)
    clrldi 4,4,32
    blr
# explore has just freed its own queues; instead of "ld r0,0x90(r1)"
    .globl qend_stub
qend_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-144(1)
    ST 3,15
    bl queue_end
    addi 1,1,144
    ld 0,16(1)
    mtlr 0
    ld 0,0x90(1)
    blr
# in-game XMB: action of module-action lines (r3 = item + 52, r4 = command) and the "must quit the game" test (r3 = the plugin's flags, r29 = command)
    .globl pressed_stub
pressed_stub:
    addi 3,3,-52
    clrldi 3,3,32
    clrldi 4,4,32
    ST 5,16
    b pressed
    .globl quit_stub
quit_stub:
    clrldi 4,29,32
    ST 5,17
    b quit
# Sony's Yes/No screen for our lines: query_stub/query2_stub = a line is asked for an interface (r3 = item, r4 = its id, r5 = result) for x-xmb/xmliboard and module-action lines, else on to Sony's
# function (its first instruction is repeated here); fill_stub, answer_stub, closed_stub = methods of our interface (r3 = interface)
    .macro Q name,n,tl
    .globl \name
\name:
    mflr 0
    std 0,16(1)
    stdu 1,-160(1)
    std 3,120(1)
    std 4,128(1)
    std 5,136(1)
    clrldi 3,3,32
    clrldi 5,5,32
    ST 6,\n
    bl asked
    cmpwi 3,0
    ld 3,120(1)
    ld 4,128(1)
    ld 5,136(1)
    addi 1,1,160
    ld 0,16(1)
    mtlr 0
    beq 1f
    li 3,0
    blr
1:  stdu 1,-0x90(1)
    .globl \tl
\tl: b \tl
    .endm
    Q query_stub,18,tail5
    Q query2_stub,19,tail6
    .globl fill_stub
fill_stub:
    clrldi 3,4,32
    ST 4,20
    b fill
    .globl answer_stub
answer_stub:
    clrldi 3,4,32
    mr 4,5
    ST 5,21
    b answer
    .globl closed_stub
closed_stub:
    ST 3,22
    b closed
# the page's "plugin is loaded" (r3 = page, r4 = plugin id): ready0 = its first instruction, then on behind it
    .globl plugged_stub
plugged_stub:
    clrldi 3,3,32
    clrldi 4,4,32
    ST 5,23
    b plugged
    .globl ready0
ready0:
    stdu 1,-0x80(1)
    .globl tail7
tail7: b tail7
# instead of vsh's notification function, in the plugin's thread. Its ninth argument, the text, is in the caller's frame. Not for us: on to vsh with everything as it was. state.toast is at 6744
    .globl catch_stub
catch_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-208(1)
    .irp r,3,4,5,6,7,8,9,10
    std \r,(96+8*\r)(1)
    .endr
    ld 3,320(1)
    clrldi 3,3,32
    ST 4,24
    bl caught
    cmpwi 3,0
    .irp r,4,5,6,7,8,9,10
    ld \r,(96+8*\r)(1)
    .endr
    ld 0,224(1)
    mtlr 0
    beq 1f
    addi 1,1,208
    li 3,0
    blr
1:  ld 3,120(1)
    addi 1,1,208
    ST 11,25
    lwz 11,6744(11)
    lwz 0,0(11)
    lwz 2,4(11)
    mtctr 0
    bctr
    .globl nothing
nothing:
    li 3,0
    blr
    .macro K name
    .globl k_\name, t_\name
k_\name:
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
t_\name: bl t_\name
    b 9f
    .endm
    K add
    K block
    K view
    K widget
    K alloc
    K new
    K name
    K open
    K pause
    K getfocus
    K seth
    K text
    K launch
    K attr
    K menu
    K utf
    K wnew
    K wend
    K draw
    K modid
    K iface
    K queue
    K qbusy
    K qfree
    K action
    K wset
    K xname
    K xset
    K oname
    K oset
    K xshow
    K oshow
    K ready
    K ask
    K state
    K row
    K layout
    .globl k_far
k_far:                                     # r3 = code, r4 = its TOC, r5.. = arguments
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
    std 2,40(1)
    mtctr 3
    mr 2,4
    mr 3,5
    mr 4,6
    mr 5,7
    bctrl
    ld 2,40(1)
    b 9f
    .globl k_method
    .globl k_method6                       # the same with one argument more
k_method6:
k_method:                                  # r3 = object, r4 = offset in its method table, r5.. = arguments
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
    std 2,40(1)
    li 0,0
    std 0,128(1)
    lfd 1,128(1)                           # some take a number with a fraction too
    lwz 10,0(3)
    lwzx 10,10,4
    mr 4,5
    mr 5,6
    mr 6,7
    mr 7,8
    mr 8,9
    mr 9,10
    lwz 0,0(10)
    lwz 2,4(10)
    mtctr 0
    bctrl
    ld 2,40(1)
9:  addi 1,1,176
    ld 0,16(1)
    mtlr 0
    blr
# k_base(number): vsh's table of layout numbers, float bits
    .globl k_base, t_base
k_base:
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
    std 2,40(1)
t_base: bl t_base
    ld 2,40(1)
    stfs 1,128(1)
    lwz 3,128(1)
    addi 1,1,176
    ld 0,16(1)
    mtlr 0
    blr
