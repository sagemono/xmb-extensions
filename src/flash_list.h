/*
 * Lines with a list of choices and lines for typed text. Both use Sony's item type x-xmb/xmliboard with fs_path.
 *
 * List of choices: fs_path = .../xmb_ext/select/NAME. X or triangle opens Sony's side menu, at most 40 entries.
 * The first line of that file says what is set now:
 *     01            two digits: the saved choice, counted from 00. A pick is written back there
 *     -0            only where the menu starts
 *     ?SOURCE...    the state is read each time (flash_state.h). Picking what is already set does nothing
 * Then one entry per line: "text" or "text|action". The action goes to the plugin in the item's module_name, like the
 * module_action of Sony's module-action items; "cobra:N=V" is done here. A text can be a name from the firmware's text
 * tables (msg_...). A state that cannot be read is not shown, and any pick runs its action.
 *
 * Text entry: fs_path = .../xmb_ext/input/NAME and module_name kensaku_plugin (Sony's Internet Search, which opens the
 * on-screen keyboard; see tools/patch_keyboard.py). The file is the text itself: UTF-8, first line only. X (or
 * triangle, Edit) opens the keyboard with the item's title and that text; Enter writes it back. It is the item's
 * second line.
 *
 * Everything else (title, info, icon ...) is written as for module-action items: Sony's code for those draws it.
 */
#ifndef MENUX
#define MENUX 352
#endif
#ifndef WRAP
#define WRAP 11000 /* where the question screen starts a new line, in 1/200 of the letter size */
#endif

/* ---- files ---- */

#define SELECT FOUR('s', 'e', 'l', 'e')
#define INPUT FOUR('i', 'n', 'p', 'u')

/* The file name, if p is a file of ours: .../xmb_ext/select/NAME or .../xmb_ext/input/NAME, in /dev_hdd0 or in an app's own folder (/dev_hdd0/game/ID/USRDIR) */
static __attribute__((noinline)) const char *name_in(const char *p, u32 dir)
{
	if (!p || W(p) != FOUR('/', 'd', 'e', 'v'))
		return 0;
	for (; *p; p++)
		if (*p == '/' && W(p + 1) == FOUR('x', 'm', 'b', '_') && W(p + 5) == FOUR('e', 'x', 't', '/') && W(p + 9) == dir) {
			for (p += 9; *p && *p != '/'; p++)
				;
			return *p ? p + 1 : 0;
		}
	return 0;
}

/* Reads the file of a list of choices into the state. Returns its path, 0 if the line is none */
static const char *load(struct state *s, u64 item)
{
	u32 fd, size = 0, i, k;
	const char *path = (const char *)(u64)(u32)k_attr(item, (u64)s->a_fs_path, 0);
	char *f = s->file;

	if (!name_in(path, SELECT))
		return 0;
	s->count = 0;
	s->current = 0;
	s->kind = ACTION_ONLY;
	if (lv2(SYS_FS_OPEN, (u64)path, O_READ, (u64)&fd, 0, 0, 0))
		return path;
	{
		u64 got = 0;

		lv2(SYS_FS_READ, fd, (u64)f, FILE_MAX, (u64)&got, 0, 0);
		lv2(SYS_FS_CLOSE, fd, 0, 0, 0, 0, 0);
		size = got;
	}
	f[size] = 0;

	/* the first line */
	if (f[0] == '?')
		s->current = read_state(s, f + 1);
	i = k = f[0] == '-';
	while (f[i] >= '0' && f[i] <= '9')
		s->current = s->current * 10 + f[i++] - '0';
	s->kind = f[0] == '?' ? TOGGLE : !k && i == 2;
	if (s->kind == TOGGLE && f[1] != '/')
		for (k = 1; (u8)f[k] >= ' '; k++)
			if (f[k] == '=')
				s->kind = VALUE_LIST;
	if (s->kind >= TOGGLE)
		s->kind = W(f + 1) == FOUR('k', 'e', 'y', ':') ? SETTING : W(f + 1) == FOUR('s', 'h', 'o', 'w') ? SHOW_FIELD : s->kind;

	/* the choices */
	for (; i < size; i++)
		if (f[i] == '|' && s->count && !s->actions[s->count - 1]) {
			f[i] = 0;
			s->actions[s->count - 1] = (u32)(u64)(f + i + 1);
		} else if (f[i] == '\n' || f[i] == '\r') {
			f[i] = 0;
			if ((u8)f[i + 1] > ' ' && s->count < MAX_CHOICES) {
				k = s->count++;
				s->menu[k][0] = (u32)(u64)(f + i + 1);
				s->menu[k][1] = (u32)(u64)s->pick[k];
				s->pick[k][0] = W(s->pick_desc);
				s->pick[k][1] = k;
				s->actions[k] = 0;
			}
		}

	if (s->current >= s->count) {
		s->current = 0;
		if (s->kind >= TOGGLE)
			s->kind = s->kind == SETTING ? SETTING_UNKNOWN : ACTION_ONLY;
	}
	return path;
}

static const char *load_input(struct state *s, u64 item);

/* Sony builds the side menu of a line: give it our entries */
void menu(u64 item, struct state *s)
{
	if (load_input(s, item)) { /* one entry, Edit */
		s->menu[0][0] = (u32)(u64)s->msg_edit;
		s->menu[0][1] = (u32)(u64)s->pick[0];
		s->pick[0][0] = W(s->pick_desc);
		s->pick[0][1] = 0;
		W(s->menu_var) = (u32)(u64)s->menu;
		W(s->menu_var + 4) = 1;
	} else if (load(s, item)) {
		W(s->menu_var) = (u32)(u64)s->menu;
		W(s->menu_var + 4) = s->count;
	} else
		k_menu(item);
}

/* ---- texts of a line ---- */

static void set_info(u64 widget, u64 utf8)
{
	u64 string[8];

	if (!widget)
		return;
	k_wnew((u64)string);
	k_utf((u64)string, utf8);
	k_method(widget, M_TEXT, (u64)string, TEXT_INFO, 0, 0, 0);
	k_wend((u64)string);
}

/* UTF-16 to UTF-8, at most n characters; control characters become spaces unless keep. Returns the length */
static u32 to_utf8(char *out, const u16 *in, u32 n, u32 keep)
{
	u32 i, k = 0, c;

	for (i = 0; i < n && (c = in[i]); i++) {
		if (c < ' ' && !keep)
			c = ' ';
		if (c < 0x80)
			out[k++] = c;
		else if (c < 0x800)
			out[k++] = 0xc0 | c >> 6, out[k++] = 0x80 | (c & 63);
		else
			out[k++] = 0xe0 | c >> 12, out[k++] = 0x80 | (c >> 6 & 63), out[k++] = 0x80 | (c & 63);
	}
	out[k] = 0;
	return k;
}

/* a text of a menu file, or the firmware's text if it is a name ("msg_...") */
static u32 resolve(char *out, u32 text, u32 n, u32 keep)
{
	const char *p = (const char *)(u64)text;
	u32 k = 0;

	if (W(text) == FOUR('m', 's', 'g', '_')) {
		const u16 *firmware = (const u16 *)(u64)(u32)k_text(text);

		if (firmware && *firmware && (k = to_utf8(out, firmware, n, keep)))
			return k;
	}
	while (k < 3 * n && p[k])
		out[k] = p[k], k++;
	out[k] = 0;
	return k;
}

/* ---- the value right of the title ----
 *
 * The saved choice stands right of the title, where the Settings menus have it. Every line of the XMB can show three
 * texts: 4 title, 5 description, 6 one more. Lines of kind 2 are Sony's own for a title with a value: the third text
 * keeps its place when the line is selected, in the other kinds it goes to the title then.
 */

/* vsh's layout numbers, see corner.c */
enum {
	L_HALF_WIDTH = 12,       /* of the picture */
	L_LETTERS = 18,          /* letter size of titles */
	L_LONGEST_TITLE = 58,
	/* the XMB's own lists */
	L_TITLE = 302,
	L_VALUE = 290,
	L_LIST = 263,
	/* Sony's Settings pages (sysconf_plugin). Their parent column moves by kind 0x16, set for the whole column in tools/patch_explore.py */
	L_SETTINGS_TITLE = 26,
	L_SETTINGS_VALUE = 91,
	L_SETTINGS_LIST = 257,
	L_SETTINGS_ICON = 1053,
};
/* L_SETTINGS_TITLE with kind 1, which adds nothing: marks the rows laid out like a Settings page */
#define SETTINGS_ROW 0x1001a

/* width of a line of text, in 1/200 of the letter size */
static u32 text_width(struct state *s, const u16 *p)
{
	u32 x = 0;

	for (; *p && *p != '\n'; p++)
		x += *p - 32u < 95 ? s->char_width[*p - 32] : 200;
	return x;
}

/* the bits of a float -> whole number, and back */
static int whole(u32 bits)
{
	int e = (int)(bits >> 23 & 255) - 127;

	return e < 0 || e > 22 ? 0 : ((bits & 0x7fffff) | 0x800000) >> (23 - e);
}

static u32 real(int v)
{
	u32 sign = 0, e = 150, m;

	if (!v)
		return 0;
	if (v < 0)
		sign = 1u << 31, v = -v;
	for (m = v; !(m >> 23); m <<= 1)
		e--;
	return sign | e << 23 | (m & 0x7fffff);
}

static int is_settings_row(u64 widget)
{
	u32 a[2] = { 0, 0 };

	if (!widget)
		return 0;
	k_method(widget, M_GET, ROW_TITLE_X, (u64)a, (u64)(a + 1), 0, 0);
	return a[0] == SETTINGS_ROW;
}

static void set_value(struct state *s, u64 item, u64 widget, u64 utf8)
{
	u16 buf[100];
	u64 string[8];
	u32 name[3], i;
	int x = 0, letters = whole(k_base(L_LETTERS)), settings_row, column;
	const u16 *title = 0;

	if (!widget)
		return;
	settings_row = is_settings_row(widget);
	column = settings_row ? L_SETTINGS_VALUE : L_VALUE;

	/* how long is the title? */
	name[0] = FOUR('t', 'i', 't', 'l');
	name[1] = FOUR('e', '_', 'r', 's');
	name[2] = FOUR('c', 0, 0, 0);
	if ((i = (u32)k_attr(item, (u64)name, 0)))
		title = (const u16 *)(u64)(u32)k_text(i);
	else if ((i = (u32)k_attr(item, (u64)s->a_title, 0))) {
		to_utf16(buf, 100, (const char *)(u64)i);
		title = buf;
	}
	if (title)
		x = text_width(s, title) * letters / 200;

	/* Only a line with a longer title gets the maximum width, its description gets it too; the rest of the title scrolls by */
	i = whole(k_base(L_LONGEST_TITLE));
	if (x > (int)i) {
		x = i;
		k_method(widget, M_SET_LAYOUT, ROW_TITLE_WIDTH, L_LONGEST_TITLE, 0, 0, 0);
	}
	/* a title longer than the room moves the value to the right */
	x += whole(k_base(settings_row ? L_SETTINGS_TITLE : L_TITLE)) + letters - whole(k_base(column));
	if (x < 0)
		x = 0;

	k_wnew((u64)string);
	k_utf((u64)string, utf8);
	k_method(widget, M_TEXT, (u64)string, TEXT_VALUE, 0, 0, 0);
	k_wend((u64)string);
	k_method6(widget, M_SET_LAYOUT2, ROW_VALUE_X, column, 0, 0, (u64)real(x) << 32, 0);

	/* its width: up to the edge of the picture */
	x = (settings_row ? whole(k_base(L_HALF_WIDTH)) + whole(k_base(L_SETTINGS_LIST)) - whole(k_base(column))
		: whole(k_base(L_HALF_WIDTH)) * 13 / 25) - x;
	if (x > 0)
		k_method6(widget, M_SET_LAYOUT2, ROW_VALUE_WIDTH, 0, 0, 0, (u64)real(x) << 32, 0);
}

/* there is a value to show */
static int has_value(struct state *s)
{
	u32 limit = (u32)(u64)s->file + TEXT_AT - 64; /* behind it the text is put together */

	return s->kind && s->kind != SETTING_UNKNOWN && s->count
		&& s->actions[s->count - 1] < limit && s->menu[s->count - 1][0] < limit;
}

/* shows the current choice. After load() */
static void show_value(struct state *s, u64 item, u64 widget)
{
	char *text = s->file + TEXT_AT;

	if (!has_value(s))
		return;
	resolve(text, s->menu[s->current][0], 64, 0);
	set_value(s, item, widget, (u64)text);
}

/*
 * A list of choices is about to open. side_menu[3]: entry to start on. As in the Settings menus the line's own value
 * goes away while it is open and the icon keeps its size (open_item, see listed()); listed() brings the value back
 * when the menu has closed.
 */
int opened(u64 item, u32 *side_menu, struct state *s)
{
	if (load(s, item)) {
		side_menu[1] = MENUX;
		side_menu[3] = s->current;
		s->open_item = item;
		s->open_widget = ITEM_WIDGET(item);
		s->open_list = 0;
		if (ITEM_WIDGET(item) && has_value(s)) {
			s->file[TEXT_AT] = 0;
			set_value(s, item, ITEM_WIDGET(item), (u64)(s->file + TEXT_AT));
		}
	}
	return 1;
}

/* ---- text entries ---- */

/* Reads the text of a text entry into state.file. Returns its path, 0 if the line is none */
static const char *load_input(struct state *s, u64 item)
{
	u32 fd, i;
	u64 got = 0;
	const char *path = (const char *)(u64)(u32)k_attr(item, (u64)s->a_fs_path, 0);
	char *f = s->file;
	const char *name = name_in(path, INPUT), *key;

	if (!name)
		return 0;
	if (*name == '=') { /* input/=NAME: a setting instead of a file */
		key = name + 1;
		key_get(s->settings, 1, &key, &f, 1536);
		return path;
	}
	if (!lv2(SYS_FS_OPEN, (u64)path, O_READ, (u64)&fd, 0, 0, 0)) {
		lv2(SYS_FS_READ, fd, (u64)f, 1535, (u64)&got, 0, 0);
		lv2(SYS_FS_CLOSE, fd, 0, 0, 0, 0, 0);
	}
	for (i = 0; i < got && (u8)f[i] >= ' '; i++)
		;
	f[i] = 0;
	return path;
}

/* the second line of a text entry: the text, or the description while it is empty. After load_input() */
static void show_input(struct state *s, u64 item, u64 widget)
{
	char *f = s->file;
	u32 info;

	if (!f[0]) {
		info = (u32)k_attr(item, (u64)s->a_info_rsc, 0);
		if (!info)
			info = (u32)k_attr(item, (u64)s->a_info, 0);
		if (info)
			resolve(f, info, 560, 1);
	}
	set_info(widget, (u64)f);
}

/* a setting was saved: tell the status display (corner.c), if it runs */
static void settings_changed(void)
{
	struct {
		u32 protocol, shared;
		u64 key;
		u32 flags, type;
		u64 name;
	} a;
	u32 id = 0;

	a.protocol = 2;
	a.shared = 0x100;
	a.key = CONFIG_KEY;
	a.flags = 2; /* only if it exists */
	a.type = 0x20000;
	a.name = 0x636f6e6669670000ul; /* "config" */
	if (lv2(SYS_EVENT_FLAG_CREATE, (u64)&id, (u64)&a, 0, 0, 0, 0))
		return;
	lv2(SYS_EVENT_FLAG_SET, id, 1, 0, 0, 0, 0);
	lv2(SYS_EVENT_FLAG_DESTROY, id, 0, 0, 0, 0, 0);
}

static int same(const char *a, const char *b)
{
	while (*a && *a == *b)
		a++, b++;
	return *a == *b;
}

/* X on a text entry: prepare the keyboard's parameters and have kensaku_plugin loaded. command: see run() */
static int edit(struct state *s, u64 item, u32 *command, const char *path)
{
	int i;
	const char *title;

	if (command[3] == 1)
		return -1;
	for (i = 0; i < 127 && path[i]; i++)
		s->input_path[i] = path[i];
	s->input_path[i] = 0;
	if (path[i])
		return -1;
	title = (const char *)(u64)(u32)k_attr(item, (u64)s->a_title, 0);
	to_utf16(s->input_title, 64, title ? title : name_in(path, INPUT));
	to_utf16(s->input_text, 512, s->file);
	s->input_param[0] = 511;
	s->input_param[1] = (u32)(u64)s->input_title;
	s->input_param[2] = (u32)(u64)s->input_text;
	s->input_param[3] = s->input_handler;
	s->input_item = item;
	trace(0x1e900000, item);
	return (int)k_modid(item + 52, (u64)command);
}

/* The keyboard was closed. string: Sony's wide string {?, text or pointer to it, .. +20 length, +24 room} */
void entered(int ok, u32 *string, struct state *s)
{
	u32 fd, size, len = string[5];
	u64 written, item = s->input_item;
	u16 *typed = (u16 *)(string[6] > 7 ? (u64)string[1] : (u64)(string + 1));
	char *f = s->file;

	trace(0x1e910000 | ok, len);
	s->input_item = 0;
	if (ok != 1 || !s->input_path[0])
		return;
	size = to_utf8(f, typed, len < 511 ? len : 511, 0);
	{
		const char *name = name_in(s->input_path, INPUT);

		if (name && *name == '=') {
			if (key_set(s->settings, name + 1, f))
				return;
			settings_changed();
			if (item)
				show_input(s, item, ITEM_WIDGET(item));
			return;
		}
	}
	if (lv2(SYS_FS_OPEN, (u64)s->input_path, O_WRITE_NEW, (u64)&fd, 0666, 0, 0))
		return;
	lv2(SYS_FS_WRITE, fd, (u64)f, size, (u64)&written, 0, 0);
	lv2(SYS_FS_CLOSE, fd, 0, 0, 0, 0, 0);
	settings_changed();
	if (item)
		show_input(s, item, ITEM_WIDGET(item));
}

/* ---- places and sizes as on a Settings page ---- */

/*
 * The XMB has drawn a line with an icon_rsc. The wrench of the Settings menus (icon_rsc tex_sett with icon_notation,
 * see ICON_NOTATIONS in tools/patch_lines.py) and lines with layout = anything, its neighbours with another icon, get the size and the
 * place they have there.
 * file: the line has a picture file (icon). Sony's function sets no place for the title then, so it stayed where the
 * widget had it: too far to the right, or on the picture after a list of choices.
 */
void sized(u64 item, u64 widget, int file)
{
	u32 name[4], icon;

	item = (u32)item;
	widget = (u32)widget;
	name[0] = FOUR('l', 'a', 'y', 'o');
	name[1] = FOUR('u', 't', 0, 0);
	if (!(u32)k_attr(item, (u64)name, 0)) {
		if (file) {
			k_method(widget, M_SET_LAYOUT, ROW_TITLE_X, L_TITLE, 0, 0, 0);
			return;
		}
		name[0] = FOUR('i', 'c', 'o', 'n');
		name[1] = FOUR('_', 'r', 's', 'c');
		name[2] = 0;
		icon = (u32)k_attr(item, (u64)name, 0);
		if (!icon || W(icon) != FOUR('t', 'e', 'x', '_') || W(icon + 4) != FOUR('s', 'e', 't', 't') || *(char *)(u64)(icon + 8))
			return;
	}
	k_method6(widget, M_SET_LAYOUT2, ROW_ICON_SIZE, L_SETTINGS_ICON, L_SETTINGS_ICON + 1, 0, 0, 0);
	k_method(widget, M_SET_LAYOUT, ROW_TITLE_X, SETTINGS_ROW, 0, 0, 0);
}

/*
 * The XMB is about to lay out a column (explore 0x104a214): column[4]..column[5] = its lists, the open one last. If
 * the open list has lines with the wrench it gets the places of a Settings page, otherwise everything goes back. A new
 * list has no lines yet: then the same as last time under this parent line, and draw() corrects it.
 */
void laid(u32 *column, struct state *s)
{
	u32 *lists = (u32 *)(u64)column[COLUMN_LISTS], n = (column[COLUMN_LISTS + 1] - column[COLUMN_LISTS]) >> 2;
	u32 open = 0, parent = 0, lines, before;
	int on = 0, i, k;

	s->column = (u32)(u64)column;
	s->column_time = now();
	if (n > 1 && n < 10) {
		open = lists[n - 1];
		lines = W(open + 80);
		before = lists[n - 2];
		before = W(before) == W(open) ? W(before + 80) : W(before + 84);
		if (before && W(before + LIST_LINES))
			parent = (u32)k_row(before, (int)W(before + LIST_CURRENT));
		if (lines && W(lines + LIST_LINES))
			for (k = W(lines + LIST_CURRENT), i = k - 14; i < k + 15 && !on; i++) {
				if (i >= 0)
					on = is_settings_row((u32)k_row(lines, i));
			}
		else
			on = parent && parent == s->settings_parent;
		if (s->force)
			on = 1;
		if (on)
			s->settings_parent = parent;
	}
	if (on)
		W(open + LIST_X) = L_SETTINGS_LIST;
	else if (open && W(open + LIST_X) == L_SETTINGS_LIST)
		W(open + LIST_X) = L_LIST;
	trace(0x1a000000 | n << 8 | on, open);
}

/* the open list turned out to have the wrench: lay its column out again */
static void lay_out_again(struct state *s)
{
	u32 *column = (u32 *)(u64)s->column, n, open;

	if (!column || s->force || now() - s->column_time > SECOND * 3)
		return;
	n = (column[COLUMN_LISTS + 1] - column[COLUMN_LISTS]) >> 2;
	if (n < 2 || n > 9)
		return;
	open = W(column[COLUMN_LISTS + 1] - 4);
	if (W(open + LIST_X) != L_LIST)
		return;
	s->force = 1;
	k_layout((u64)column, 0);
	s->force = 0;
}

/*
 * The side menu of a list of choices: as in the Settings menus the current choice opens level with the line's title.
 * vsh moves the menu down by this many lines. It shows seven lines at a time (LowerMenu in explore_plugin_full.rco),
 * three of them above the current one unless the list begins or ends there.
 */
int lines(struct state *s, int sony)
{
	int above = s->current, n = s->count;

	if (!s->open_item)
		return sony;
	if (n > 7) {
		int first = above - 3;

		if (first > n - 7)
			first = n - 7;
		if (first < 0)
			first = 0;
		above -= first;
	}
	return -1 - above;
}

/* Sony draws a line of type xmliboard. 1: it was one of ours */
int draw(u64 item, u64 widget, struct state *s)
{
	u32 keep;
	const char *path = load_input(s, item);

	if (!path && !load(s, item))
		return 0;
	keep = W(item + 56);
	if (!path) /* before the texts: it empties them */
		k_method(widget, M_SET_NUMBER, ROW_KIND, 2, 0, 0, 0);
	if (s->open_item && (s->open_item == (u32)item || s->open_widget == (u32)widget)) /* the list was built again under the open menu */
		s->open_item = 0;
	k_draw(item + 48, widget);
	W(item + 56) = keep; /* module-action keeps the widget at +56, xmliboard at +60 */
	ITEM_WIDGET(item) = widget;
	W(item + 64) = 0;
	keep = is_settings_row(widget);
	if (!path)
		show_value(s, item, widget);
	else {
		if (s->input_item && same(path, s->input_path)) /* the list may be rebuilt while the keyboard is open: keep to the item on screen */
			s->input_item = item;
		if (s->file[0])
			set_info(widget, (u64)s->file);
	}
	if (keep)
		lay_out_again(s);
	return 1;
}
