# Replaces the call that creates a column's loader. r3 = XML address, r4..r7 = other arguments, passed through untouched.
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
    mr 5,3
    .globl hi
hi: lis 4,0
    .globl lo
lo: addi 4,4,0
    clrldi 4,4,32
    bl 1f
strings:
    .macro S size:req, t:vararg
9:  .asciz \t
    .org 9b+\size
    .endm
    S 40,  "xmb://localhost/dev_hdd0/vsh/xmb_ext/"               # column_url
    S 16,  "/dev_hdd0/game"                                      # game_dir
    S 24,  "/USRDIR/xmb_ext.xml"                                 # app_menu
    S 32,  "/dev_hdd0/vsh/xmb_ext/apps"                          # loose_dir
    S 48,  "/dev_hdd0/vsh/xmb_ext/category_custom.xml"           # own_menu
    S 40,  "/dev_hdd0/vsh/xmb_ext/column.xml"                    # column_xml
    S 16,  "<!--APPS-->"                                         # marker
    S 16,  "</Items>"                                            # items_close
    S 96,  "<?xml version=\"1.0\" encoding=\"UTF-8\"?>\n<XMBML version=\"1.0\">\n<View id=\"root\">\n<Items>\n" # file_head
    S 56,  "<Query class=\"type:x-xmb/folder-pixmap\" key=\""    # link_key
    S 16,  "\" src=\"#"                                          # link_src
    S 8,   "\"/>\n"                                              # tag_done
    S 24,  "</Items>\n</View>\n"                                 # root_tail
    S 16,  "</XMBML>\n"                                          # file_tail
    S 16,  "\n<View id=\""                                       # view_id
    S 40,  "\">\n<Attributes>\n<Table key=\"m\">\n"              # view_table
    S 16,  "<Pair key=\""                                        # pair_key
    S 16,  "\"><String>"                                         # pair_string
    S 24,  "</String></Pair>\n"                                  # pair_done
    S 40,  "</Table>\n</Attributes>\n<Items>\n"                  # table_done
    S 16,  " class=\""                                           # put_class
    S 8,   "\" key=\""                                           # put_key
    S 16,  "\" attr=\"m"                                         # put_attr
    S 8,   "\" src=\""                                           # put_src
    S 8,   "ext_"                                                # key_prefix
    S 8,   "root"                                                # root
    S 8,   "#"                                                   # hash
    S 16,  "xmb://localhost"                                     # host
    S 8,   "<Query"                                              # tag_query
    S 8,   "<Item"                                               # tag_item
    S 8,   "<Items"                                              # tag_items
    S 8,   "<View"                                               # tag_view
    S 8,   "<Table"                                              # tag_table
    S 8,   "<Pair"                                               # tag_pair
    S 8,   "<String"                                             # tag_string
    S 8,   "</View>"                                             # view_close
    S 16,  "</Table>"                                            # table_close
    S 8,   "</Pair>"                                             # pair_close
    S 8,   "<!--"                                                # comment_open
    S 8,   "-->"                                                 # comment_close
    S 8,   "id"                                                  # id
    S 8,   "key"                                                 # key
    S 8,   "attr"                                                # attr
    S 8,   "src"                                                 # src
    S 8,   "class"                                               # class
    S 8,   "title"                                               # title
    S 8,   "icon"                                                # icon
    S 16,  "/ICON0.PNG"                                          # icon0
    S 56,  "/dev_flash/vsh/resource/explore/icon/widget.png"     # default_icon
    S 16,  "str_noitem"                                          # str_noitem
    S 24,  "msg_error_no_content"                                # msg_empty
    S 32,  "type:x-xmb/folder-pixmap"                            # folder_class
    S 8,   "needs"                                               # needs
    S 16,  "\" needs=\""                                         # put_needs
    S 56,  "/dev_flash/vsh/resource/explore/xmb/category_custom.xml" # flash_menu
1:  mflr 3
    bl scan
    ld 3,128(1)
    ld 4,136(1)
    ld 5,144(1)
    ld 6,152(1)
    ld 7,160(1)
    addi 1,1,192
    ld 0,16(1)
    mtlr 0
    .globl tail
tail: b tail
