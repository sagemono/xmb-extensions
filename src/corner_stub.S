# stub replaces the call that turns the finished UTF-16 text into Sony's text object: r3 = destination, r4 = text (in the caller's frame).
# stop_stub replaces the first call of the plugin's stop function. hi/lo and hi2/lo2 get the address of our state by relocation.
    .text
    .globl stub
stub:
    mflr 0
    std 0,16(1)
    stdu 1,-160(1)
    std 3,128(1)
    std 4,136(1)
    .globl hi
hi: lis 5,0
    .globl lo
lo: addi 5,5,0
    clrldi 5,5,32
    bl names_
    bl corner
    ld 3,128(1)
    ld 4,136(1)
    addi 1,1,160
    ld 0,16(1)
    mtlr 0
    .globl tail
tail: b tail
# r3 = names, r6 = worker, r7 = its thread's name
names_:
    mflr 8
    bl 1f
names:
    .macro S size:req, t:vararg
9:  .asciz \t
    .org 9b+\size
    .endm
    S 40, "/dev_hdd0/vsh/xmb_ext/settings.txt"
    S 16, "corner"
    S 16, "banner"
    S 16, "unit"
    S 16, "rate"
    S 16, "battery"
    S 16, "clock"
    S 16, "corner_margin"
    S 12, "/dev_hdd0"
    S 4, "--"
    S 12, "indi_adjust"
    S 16, "system_plugin"
    S 12, "page_busy"
    S 20, "busy_icon"
    S 20, "busy_icon_anim1"
    S 20, "busy_icon_shadow"
    S 20, "page_notification"
    S 8, "ip_text"
tname:
    S 16, "xmb_ext_sensors"
1:  mflr 3
    mtlr 8
    addi 7,3,tname-names
    addis 6,3,(worker-names)@ha
    addi 6,6,(worker-names)@l
    clrldi 6,6,32
    blr
# CEX. make_stub replaces the call (0x1009fb8) of the function that fills the XMB's first page, tick_stub is the function of our text's timer (r3 = the text)
    .globl make_stub
make_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
    .globl tail4
tail4: bl tail4
    std 3,128(1)
    .globl hi4
hi4: lis 4,0
    .globl lo4
lo4: addi 4,4,0
    clrldi 4,4,32
    bl names_
    bl make
    ld 3,128(1)
    addi 1,1,176
    ld 0,16(1)
    mtlr 0
    blr
    .globl tick_stub
tick_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
    clrldi 4,3,32
    .globl hi5
hi5: lis 5,0
    .globl lo5
lo5: addi 5,5,0
    clrldi 5,5,32
    bl names_
    bl tick
    addi 1,1,176
    ld 0,16(1)
    mtlr 0
    blr
    .globl stop_stub
stop_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-160(1)
    std 3,128(1)
    std 4,136(1)
    .globl hi2
hi2: lis 3,0
    .globl lo2
lo2: addi 3,3,0
    clrldi 3,3,32
    bl stop
    ld 3,128(1)
    ld 4,136(1)
    addi 1,1,160
    ld 0,16(1)
    mtlr 0
    .globl tail2
tail2: b tail2
# end_stub replaces the call of the function with which Sony takes its own texts out of "system_plugin" when the XMB goes away
    .globl end_stub
end_stub:
    mflr 0
    std 0,16(1)
    stdu 1,-160(1)
    std 3,128(1)
    .globl hi3
hi3: lis 3,0
    .globl lo3
lo3: addi 3,3,0
    clrldi 3,3,32
    bl unedge
    ld 3,128(1)
    addi 1,1,160
    ld 0,16(1)
    mtlr 0
    .globl tail3
tail3: b tail3
# Sony's functions, called from corner() with the plugin's own TOC still in r2; they need the larger ELFv1 frame
    .macro K name
    .globl k_\name, t_\name
k_\name:
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
t_\name: bl t_\name
    addi 1,1,176
    ld 0,16(1)
    mtlr 0
    blr
    .endm
    K texts
    K reload
    K next
    K start
    K drop
    K free
    K make
    K page
    K view
    K find
    K widget
    K string
    K unstring
    K alloc
    K phtext
    K name
    K rgb
    K never
    K timer
# k_every(widget, number, descriptor): a timer of 200 ms. The time is the first number with a point and takes the place of r5
    .globl k_every
k_every:
    lis 0,0x4348
    stw 0,-16(1)
    lfs 1,-16(1)
    mr 6,5
    li 7,0
    b k_timer
# k_fade(widget, four floats, seconds as float bits): method 0x13c, the change of colour number 0x1000002
    .globl k_fade
k_fade:
    lwz 9,0(3)
    lwz 11,0x13c(9)
    stw 5,-16(1)
    lfs 1,-16(1)
    li 0,0
    stw 0,-16(1)
    lfs 2,-16(1)
    mr 6,4
    lis 4,0x100
    ori 4,4,2
    li 5,0
    li 7,0
    b far
# k_call(widget, method, two numbers), f1 = 0
    .globl k_call
k_call:
    lwz 9,0(3)
    lwzx 11,9,4
    mr 4,5
    mr 5,6
    li 0,0
    stw 0,-16(1)
    lfs 1,-16(1)
    b far
# k_base(number), k_scale(number): the two tables of layout numbers of vsh, float bits
    .macro N name
    .globl k_\name, t_\name
k_\name:
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
t_\name: bl t_\name
    stfs 1,128(1)
    lwz 3,128(1)
    addi 1,1,176
    ld 0,16(1)
    mtlr 0
    blr
    .endm
    N base
    N scale
# k_left(descriptor of GetTextWidth, text widget, gap as float bits): -(width + gap), float bits
    .globl k_left
k_left:
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
    std 2,40(1)
    stw 5,128(1)
    lwz 0,0(3)
    mtctr 0
    lwz 2,4(3)
    mr 3,4
    bctrl
    ld 2,40(1)
    lfs 0,128(1)
    fadds 0,0,1
    fneg 0,0
    stfs 0,128(1)
    lwz 3,128(1)
    addi 1,1,176
    ld 0,16(1)
    mtlr 0
    blr
# k_place(widget, kind of x, kind of y, 0, two times two floats): method 0x58
    .globl k_place
k_place:
    lwz 9,0(3)
    lwz 11,0x58(9)
    b far
# k_settext(text widget, Sony's string, 0): method 0x118. k_pad(descriptor in vsh, port, two bytes for the answer)
    .globl k_settext
k_settext:
    lwz 9,0(3)
    lwz 11,0x118(9)
    b far
    .globl k_net
k_net:
    .globl k_pad
k_pad:
    mr 11,3
    mr 3,4
    mr 4,5
far:
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
    std 2,40(1)
    lwz 0,0(11)
    mtctr 0
    lwz 2,4(11)
    bctrl
    ld 2,40(1)
    addi 1,1,176
    ld 0,16(1)
    mtlr 0
    blr
# k_color(widget, four floats): method 0x80 of a widget, its colour and opacity
    .globl k_color
k_color:
    mflr 0
    std 0,16(1)
    stdu 1,-176(1)
    std 2,40(1)
    lwz 9,0(3)
    lwz 9,0x80(9)
    lwz 0,0(9)
    mtctr 0
    lwz 2,4(9)
    bctrl
    ld 2,40(1)
    addi 1,1,176
    ld 0,16(1)
    mtlr 0
    blr
