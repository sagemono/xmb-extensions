/*
 * What all parts of flash.c share: the state, Sony's functions, system calls.
 * The parts are one program (see flash.c); they are .h files because the build compiles one C file for each blob.
 */
#include "lv2.h"
#include "config.h"

/* what a list of choices does with a pick: state.kind */
enum {
	ACTION_ONLY = 0,       /* runs the action; no current choice is known */
	SAVED_NUMBER,          /* first line "01": the pick is written there */
	TOGGLE,                /* first line "?...": two states, read each time */
	VALUE_LIST,            /* "?...=A,B,C": any length, every pick runs its action */
	SETTING,               /* "?key:NAME=A,B,C": a line of the settings file */
	SHOW_FIELD,            /* "?show:CPU: %cpu": off, corner, banner, both */
	SETTING_UNKNOWN,       /* SETTING or SHOW_FIELD, but its value is none of the choices */
};

#define MAX_CHOICES 40
#define FILE_MAX 3072
#define TEXT_AT 1100           /* a text that is being shown is put together at this place of state.file */

/* Filled in by tools/patch_lines.py, which has the same list (STATE_FIELDS). Its texts are the ones C code without a data segment cannot have itself */
struct state {
	/* the Information Board: one Flash window */
	u32 vtable, board, added;
	int size[2];
	char base[64], url[196], widget_name[16], view[16], page[32];
	u32 pos[4], dim[4];            /* raw floats */
	u32 open_slot;                 /* import slot of the player's "open" */
	u32 key_handler, focused, old_focus, mode;
	char word[5][8], digit[2][4];  /* names of a key message's fields; "0" and "1" */
	u32 sony_keys, keys[94];
	u64 since;
	u32 off, player_up, iface[8];
	char off_file[48], text_use[8], text_board[24];
	u16 text[64];
	u32 nav_handler, sony_nav[2];

	/* lists of choices */
	u32 menu_var, pick_desc, count, current;
	u32 menu[MAX_CHOICES][2], pick[MAX_CHOICES][2], actions[MAX_CHOICES], kind;
	char a_fs_path[8];             /* a_...: names of attributes */
	char action[64];               /* the last byte: number of the choice + 1 while it waits for its plugin */
	char file[FILE_MAX + 4];

	/* text entries */
	u32 input_handler, input_item;
	char a_title[8], input_action[16];
	u32 input_param[4];
	char input_path[128];
	u16 input_title[64], input_text[512];
	char msg_edit[16];

	u32 queue, ingame_plugin;
	char a_module_name[12], a_ingame[8];

	/* questions and windows with a text */
	u32 ask_iface[2], asking, answered;
	char a_confirm[8], a_info_rsc[12], a_info[8];
	u32 pad;

	u32 eeprom_at[4], eeprom_value[4];
	u64 eeprom_time[4];
	u8 char_width[96];             /* of the system font, 32 to 126; 200 = the letter size */
	u32 fresh_item, picked_item;
	u64 fresh_time, picked_time;
	char settings[40], key_corner[8], key_banner[8];
	u32 seen[2];                   /* the text entries seen last */
	u64 seen_time;
	u32 window_item;               /* line with result = window whose plugin is being loaded */
	volatile u32 message;          /* NOT_WAITING ... */
	u32 toast, catcher, telling;

	/* the open list of choices */
	u32 open_item;
	char a_result[8];
	u32 themed, open_widget, open_list, spare;
	u32 column, settings_parent, force;
	u64 column_time;
	char text_busy[160], text_late[96];
};
_Static_assert(__builtin_offsetof(struct state, queue) == 6404 && __builtin_offsetof(struct state, ingame_plugin) == 6408
	&& __builtin_offsetof(struct state, char_width) == 6544 && __builtin_offsetof(struct state, fresh_item) == 6640
	&& __builtin_offsetof(struct state, toast) == 6744 && __builtin_offsetof(struct state, open_item) == 6756
	&& __builtin_offsetof(struct state, themed) == 6768 && sizeof(struct state) == 7064,
	"offsets used in flash_stub.S");

/* ---- Sony's functions in explore_plugin; flash_stub.S calls them, tools/patch_lines.py puts their addresses in ---- */

/* the player */
extern u64 k_add(u64 state);
extern u64 k_block(u64);
extern u64 k_open(u64 board, u64 base, u64 url);
extern u64 k_pause(u64 board, u64);
extern u64 k_launch(u64 url, u64);             /* opens an address: browser, Store */

/* widgets */
extern u64 k_view(u64 name);
extern u64 k_widget(u64 page, u64 name);
extern u64 k_alloc(u64 size);
extern u64 k_new(u64 memory, u64 parent, u64 size);
extern u64 k_name(u64 widget, u64 name);
extern u64 k_method(u64 object, u64 method, u64, u64, u64, u64, u64);
extern u64 k_method6(u64 object, u64 method, u64, u64, u64, u64, u64, u64);
extern u64 k_getfocus(void);
extern u64 k_seth(u64 object, u64 event, u64 handler, u64);
extern u32 k_base(u64 number);                 /* vsh's layout numbers, the bits of a float; see corner.c */

/* lines of the XMB */
extern u64 k_attr(u64 item, u64 name, u64);    /* an attribute (<Pair>) of a line */
extern u64 k_menu(u64 item);
extern u64 k_draw(u64 item_48, u64 widget);
extern u64 k_modid(u64 item_52, u64 command);  /* what a line with a module_name does when X is pressed: returns the plugin's number */
extern u64 k_action(u64 item, u64 command);
extern u64 k_state(u64 list, u64 form, u64 line);
extern u64 k_row(u64 list, long line);
extern u64 k_layout(u64 column, u64);

/* plugins and jobs */
extern u64 k_iface(u64 plugin, u64 name);
extern u64 k_ready(u64 page, u64 plugin);
extern u64 k_queue(void);
extern u64 k_qbusy(u64 queue);
extern u64 k_qfree(u64 queue);

/* texts. Wide strings are Sony's objects of 32 bytes */
extern u64 k_text(u64 name);                   /* msg_...: a text of the firmware, UTF-16 */
extern u64 k_utf(u64 string, u64 utf8);
extern u64 k_wnew(u64 string);
extern u64 k_wset(u64 string, u64 utf16);
extern u64 k_wend(u64 string);

/* Yes/No questions; "Enter" and "Back" at the bottom */
extern u64 k_ask(u64 page, u64);
extern u64 k_xname(void), k_oname(void);
extern u64 k_xset(u64 old, u64 name), k_oset(u64 old, u64 name);
extern u64 k_xshow(u64 on), k_oshow(u64 on);

/* calls any function by its address and TOC */
extern u64 k_far(u64 code, u64 toc, u64, u64, u64);

/* k_method: places in a widget's table of methods */
enum {
	M_REMOVE = 0x10,
	M_PLACE = 0x58,
	M_SIZE = 0x5c,
	M_SET_NUMBER = 0xa8,     /* attribute = number */
	M_SET_LAYOUT = 0xec,     /* attribute = one of vsh's layout numbers */
	M_SET_LAYOUT2 = 0xf0,    /* attribute = layout number and a distance */
	M_GET = 0xfc,
	M_TEXT = 0x118,
	M_FOCUS = 0x130,
};

/* attributes of the widget that draws a line */
enum {
	ROW_KIND = 78,           /* 2: a title with a value next to it */
	ROW_ICON_SIZE = 100,
	ROW_TITLE_X = 105,
	ROW_TITLE_WIDTH = 106,
	ROW_VALUE_X = 108,
	ROW_VALUE_WIDTH = 109,
};
/* the texts a line can show */
enum { TEXT_INFO = 5, TEXT_VALUE = 6 };

#define W(a) (*(volatile u32 *)(u64)(u32)(u64)(a))

/* places in Sony's objects */
#define ITEM_WIDGET(item) W((item) + 60)       /* what draws the line now, 0 when it has left the screen */
#define COLUMN_LISTS 4
#define LIST_X 188
#define LIST_LINES 0x290
#define LIST_CURRENT 0x29c

/* for tests: two numbers to the console's log */
#ifdef DEBUG
static void trace(u32 a, u32 b)
{
	char t[20];
	int i;

	for (i = 0; i < 8; i++) {
		u32 x = a >> (28 - 4 * i) & 15, y = b >> (28 - 4 * i) & 15;

		t[1 + i] = x + (x < 10 ? '0' : 87);
		t[10 + i] = y + (y < 10 ? '0' : 87);
	}
	t[0] = '#';
	t[9] = ' ';
	t[18] = '\n';

	u32 n;
	register u64 r3 asm("3") = 0;
	register u64 r4 asm("4") = (u64)t;
	register u64 r5 asm("5") = 19;
	register u64 r6 asm("6") = (u64)&n;
	register u64 r11 asm("11") = SYS_TTY_WRITE;
	asm volatile("sc"
		: "+r"(r3), "+r"(r4), "+r"(r5), "+r"(r6), "+r"(r11)
		:
		: "0", "7", "8", "9", "10", "12", "ctr", "lr", "cr0", "memory");
}
#else
#define trace(a, b)
#endif

/* ---- system calls ---- */

/* returns 64 bits, for peeks */
static long lv2_long(u64 number, u64 a, u64 b, u64 c, u64 d, u64 e, u64 f)
{
	register u64 r3 asm("3") = a;
	register u64 r4 asm("4") = b;
	register u64 r5 asm("5") = c;
	register u64 r6 asm("6") = d;
	register u64 r7 asm("7") = e;
	register u64 r8 asm("8") = f;
	register u64 r11 asm("11") = number;

	asm volatile("sc"
		: "+r"(r3), "+r"(r4), "+r"(r5), "+r"(r6), "+r"(r7), "+r"(r8), "+r"(r11)
		:
		: "0", "9", "10", "12", "ctr", "lr", "cr0", "cr1", "cr5", "cr6", "cr7", "xer", "memory");
	return r3;
}

static long lv2(u64 number, u64 a, u64 b, u64 c, u64 d, u64 e, u64 f)
{
	return (int)lv2_long(number, a, b, c, d, e, f);
}

#define KS(n, a, b, c, d) lv2(n, (u64)(a), (u64)(b), (u64)(c), (u64)(d), 0, 0)
#define KEYS_WRITE
#include "keys.h"
