/*
 * Everything of ours that explore_plugin does with its lines. Runs on the thread that draws. flash_stub.S holds the
 * places where Sony's code calls it, tools/patch_lines.py puts them in.
 *
 *     flash.h          the state, Sony's functions, system calls
 *     flash_board.h    the Information Board, a Flash window
 *     flash_state.h    what a list of choices is set to now
 *     flash_list.h     lines with a list of choices or a typed text: reading, drawing, layout
 *     this file        pressing X: questions, picks, actions of plugins, windows with a result
 *
 * No imports, no TOC, no globals: the state is a part of the data segment that tools/patch_lines.py adds.
 */
#include "flash.h"
#include "flash_board.h"
#include "flash_state.h"
#include "flash_list.h"

#define ACT0 FOUR('A', 'C', 'T', '0') /* a plugin's interface for actions */

/* ---- handing an action to a plugin ---- */

/*
 * xai_plugin works on one action at a time and ignores every other one without a word (its 'ACT0' starts with
 * lwz rX,variable(r2); lwz r0,4(rX); cmpwi). One that never ends, as on 2027-01-01 when the console's flash did not
 * answer, makes all its lines dead until a restart. 0 also for a plugin that is made differently.
 */
static int is_busy(u32 method)
{
	u32 i, c, a, code = W(method);

	for (i = 0; i < 16; i++) {
		c = W(code + 4 * i);
		if ((c & 0xfc1f0000) != 0x80020000) /* lwz rX,..(r2) */
			continue;
		a = c >> 21 & 31;
		if (W(code + 4 * i + 4) == (0x80000004 | a << 16)) { /* lwz r0,4(rX) */
			a = W(W(method + 4) + (int)(short)c);
			return a && W(a + 4) == 1;
		}
	}
	return 0;
}

/* Second step, after the XMB has loaded the plugin run() asked for: give it the action. 0: the columns stay visible (bar_action none) */
int act(u64 item, u64 plugin, struct state *s)
{
	u32 iface;
	const char *path = (const char *)(u64)(u32)k_attr(item, (u64)s->a_fs_path, 0);

	if (path && s->input_item && same(path, s->input_path)) { /* the keyboard */
		iface = (u32)k_iface(plugin, ACT0);
		if (iface) {
			iface = W(iface);
			k_far(W(iface), W(iface + 4), (u64)s->input_action, 0, 0);
		}
		return 0;
	}
	if (!s->action[63] || !name_in(path, SELECT))
		return -1;
	iface = (u32)k_iface(plugin, ACT0);
	trace(0xac200000 | (plugin & 0xffff), iface ? W(s->action + 3) : 0);
	if (iface && is_busy(W(iface))) { /* it would be ignored; plugged() says so */
		s->action[63] = 0;
		return 0;
	}
	{
		u32 k = s->action[63] - 1;

		if (load(s, item) && (s->kind == TOGGLE || s->kind == VALUE_LIST) && k < s->count) { /* show the new state now; refresh() reads the real one again */
			int j;

			for (j = 0; j < 4; j++)
				s->eeprom_at[j] = 0;
			s->current = k;
			show_value(s, item, ITEM_WIDGET(item));
			s->picked_item = item;
			s->picked_time = now();
		}
	}
	s->action[63] = 0; /* handed over. The text has to stay: the plugin keeps the pointer and reads it later in its own thread */
	if (iface) {
		iface = W(iface);
		k_far(W(iface), W(iface + 4), (u64)s->action, 0, 0);
	}
	return 0;
}

/* ---- questions ---- */

/*
 * confirm = TEXT on a line that runs something or has a list of choices: Sony's own Yes/No screen first, the one of
 * "Turn Off System". The page opens it when a line's action returns -1 with command[4] = 1, asks the line for the
 * interface that fills the screen (query_stub, asked()) and, after Yes, runs the line again with command[3] = 3 and
 * the number we gave, here the picked entry. 1: the question comes.
 */
static int question(struct state *s, u64 item, u32 *command, u32 pick)
{
	u32 i, j = 0, n = 0, x, widest = 0, t = (u32)k_attr(item, (u64)s->a_confirm, 0);
	u16 *out = s->input_text, text[512];
	const u16 *in = 0;

	if (!t || !*(char *)(u64)t)
		return 0;
	if (W(t) == FOUR('m', 's', 'g', '_'))
		in = (const u16 *)(u64)(u32)k_text(t);
	if (!in || !*in) {
		to_utf16(out, 512, (const char *)(u64)t);
		in = out;
	}

	/* firmware texts end in "Press X to continue or O to go back" with the signs of the buttons: the screen has Yes and No instead */
	for (; *in && *in != 0xf880 && *in != 0xf881 && n < 511; in++)
		if (*in != '\t' && (*in != ' ' || (n && text[n - 1] != '\n')))
			text[n++] = *in;
	if (*in)
		while (n && text[n - 1] != '\n')
			n--;
	while (n && text[n - 1] <= ' ')
		n--;
	text[n] = 0;
	if (!n)
		return 0;

	/* The screen centres the text as a block, its lines start at the left: spaces in front of the shorter ones. Not in a text with a line that wraps: those are paragraphs */
	for (i = 0; i < n; i++)
		if (!i || text[i - 1] == '\n') {
			x = text_width(s, text + i);
			if (x > widest)
				widest = x;
		}
	t = widest > WRAP ? 0 : 511 - n; /* from here on: room for spaces. One is 69 wide, half of it on each side */
	for (i = 0; i < n; i++) {
		if (text[i] != '\n' && (!i || text[i - 1] == '\n'))
			for (x = text_width(s, text + i); x + 69 <= widest && t; x += 138, t--)
				out[j++] = ' ';
		out[j++] = text[i];
	}
	out[j] = 0;

	s->asking = item;
	command[4] = 1;
	command[0] = pick;
	trace(0xa5c00000 | pick, item);
	return 1;
}

/* ---- keeping lines up to date ---- */

/*
 * The highlight came to this line, or a menu over the list closed: read its state again, another line may have changed
 * it (Region Tools sets the DVD TV system too). Not right after a pick: the plugin is still at work and the old state
 * would come back.
 */
static void refresh(struct state *s, u64 item)
{
	u64 t = now();

	if (ITEM_WIDGET(item) && name_in((const char *)(u64)(u32)k_attr(item, (u64)s->a_fs_path, 0), INPUT)) { /* for refresh_inputs() */
		if (t - s->seen_time > SECOND / 10)
			s->seen[0] = s->seen[1] = 0;
		s->seen[s->seen[0] && s->seen[0] != (u32)item] = item;
		s->seen_time = t;
	}
	if (!ITEM_WIDGET(item) || (item == s->picked_item && t - s->picked_time < SECOND * 3)
		|| (item == s->fresh_item && t - s->fresh_time < SECOND / 2))
		return;
	s->fresh_item = item;
	s->fresh_time = t;
	if (load_input(s, item))
		show_input(s, item, ITEM_WIDGET(item));
	else if (load(s, item))
		show_value(s, item, ITEM_WIDGET(item));
}

/*
 * explore has just given a list its form: 2 or 3 = a side menu is open, all lines but the selected one lose their texts
 * and the selected line grows; 0 or 1 = normal (vsh 0x3bb6f0). The Settings menus do not let it grow, so for our lists
 * of choices the selected line gets the normal form. When the list is back to normal the value comes back, unless the
 * line is gone.
 */
void listed(u64 list, u32 form, struct state *s)
{
	u64 item = s->open_item;

	if (!item)
		return;
	if ((form & ~1u) == 2) {
		s->open_list = list;
		k_state(list, form - 2, W(list + LIST_CURRENT));
	} else if (form < 2 && s->open_list == (u32)list) {
		s->open_item = 0;
		if (ITEM_WIDGET(item) == s->open_widget && load(s, item))
			show_value(s, item, s->open_widget);
	}
}

/* When a menu closes, the page asks all visible lines for their state and then, at once, runs the pick. So the text entries seen just before the pick are still there and can show what it changed */
static void refresh_inputs(struct state *s)
{
	int i;

	if (now() - s->seen_time < SECOND / 10)
		for (i = 0; i < 2; i++)
			if (s->seen[i] && load_input(s, s->seen[i]))
				show_input(s, s->seen[i], ITEM_WIDGET(s->seen[i]));
}

/* ---- Sony's question screen asks us ---- */

/* A line is asked for an interface. 1: it is ours, in *out */
int asked(u64 item, u64 id, u32 *out, struct state *s)
{
	if ((u32)(id >> 32) == 0x63e359c4 && s->open_item != (u32)item) /* its state: the highlight came to it */
		refresh(s, item);
	if (id != 0x3bc36e8f46974728 || s->asking != (u32)item)
		return 0;
	*out = (u32)(u64)s->ask_iface;
	return 1;
}

/* fills the screen: with our text, as a Yes/No question or as a window that only tells something */
int fill(u32 *screen, struct state *s)
{
	u64 string[8];

	trace(0xa5c10000, screen[20]);
	if (!s->asking)
		return 0;
	k_wset((u64)(screen + 1), (u64)s->input_text);
	if (s->telling) { /* as Sony fills it for "Intellectual Property Notices" */
		screen[0] = 0;
		screen[9] = 2;
		screen[11] = 4;
		*(char *)(screen + 15) = 1;
		screen[16] = 0;
		k_oset((u64)string, (u32)k_oname());
		k_wend((u64)string);
		k_oshow(1);
		return 1;
	}
	screen[0] = 0; /* Yes/No, starts on No */
	screen[9] = 0;
	screen[10] = 1;
	screen[11] = 0;
	*(char *)(screen + 15) = 1;
	screen[16] = 0;
	s->answered = screen[20];
	k_xset((u64)string, (u32)k_xname());
	k_wend((u64)string);
	k_oset((u64)string, (u32)k_oname());
	k_wend((u64)string);
	k_xshow(1);
	k_oshow(1);
	return 1;
}

/* button 0 = Yes: run the line again with command[3] = 3 */
int answer(u32 *out, int button, struct state *s)
{
	trace(0xa5c20000, button);
	out[0] = 1;
	out[1] = button || s->telling ? 0 : 3;
	out[2] = s->answered;
	return 0;
}

int closed(struct state *s)
{
	s->asking = 0;
	k_oshow(0);
	if (s->telling)
		s->telling = 0;
	else
		k_xshow(0);
	return 0;
}

/* ---- result = window ----
 *
 * On a line that only tells something (temperatures, IDs ...): its plugin's message goes into the window of "About This
 * Game" and "Intellectual Property Notices", which stays until O, instead of a notification that fades. xai_plugin
 * keeps the address of vsh's notification function in a variable of its own; while such a line runs that variable leads
 * to catch_stub. If no message comes within three seconds everything is put back, and a later one is shown Sony's way.
 */
enum { NOT_WAITING = 0, WAITING, ARRIVED, COPYING }; /* state.message */
#define SWAP(p, from, to) __sync_bool_compare_and_swap(p, from, to)

/* Instead of vsh's notification function. Runs in the plugin's thread while the drawing thread waits in plugged(). 1: the text was for the window */
int caught(const u16 *text, struct state *s)
{
	u32 i = 0;
	u16 *out = s->input_text;

	if (!(u32)(u64)text || !SWAP(&s->message, WAITING, COPYING))
		return 0;
	for (; *text && i < 511; text++)
		if (*text == '\n' && text[1] == ' ') /* xai_plugin breaks IDs in two for the small notification: put together again */
			while (text[1] == ' ')
				text++;
		else if (*text != '\t' && (*text != ' ' || (i && out[i - 1] != '\n')))
			out[i++] = *text;
	out[i] = 0;
	asm volatile("sync");
	s->message = ARRIVED;
	return 1;
}

/* opens the window with this text, or with what caught() left */
static void tell(struct state *s, u64 page, u64 item, const char *text)
{
	if (text)
		to_utf16(s->input_text, 512, text);
	s->asking = item;
	s->telling = 1;
	if (!(k_ask(page, 0) & 0xff))
		s->asking = s->telling = 0;
}

/* The plugin of the page's line is loaded: Sony's function (k_ready) gives it the action */
u64 plugged(u64 page, u64 plugin, struct state *s)
{
	u64 result, start, item = s->window_item;
	u32 iface, i, p, list, slot = 0;

	s->window_item = 0;
	iface = (u32)k_iface(plugin, ACT0);
	if (iface && W(page + 28) && is_busy(W(iface))) {
		trace(0x3e7u << 20, iface);
		result = k_ready(page, plugin);
		tell(s, page, W(page + 28), s->text_busy);
		return result;
	}
	if (!item || W(page + 28) != (u32)item)
		return k_ready(page, plugin);

	/* find the plugin's variable: its own list of addresses starts at its TOC - 0x8000 */
	if (iface && (s->toast = export(FOUR('v', 's', 'h', 'c'), 0xa20e43db))) {
		list = W(W(iface) + 4) - 0x8000;
		for (i = 0; i < 1024 && !slot; i++) {
			p = W(list + 4 * i);
			if (p - list < 0x8000 && !(p & 3) && W(p) == s->toast)
				slot = p;
		}
	}
	trace(0x3e5u << 20 | (plugin & 0xffff), slot);
	if (!slot)
		return k_ready(page, plugin);

	s->message = WAITING;
	W(slot) = s->catcher;
	result = k_ready(page, plugin);
	for (start = now(); s->message == WAITING && now() - start < SECOND * 3;)
		lv2(SYS_USLEEP, 1000, 0, 0, 0, 0, 0);
	trace(0x3e6u << 20 | s->message, (now() - start) / 79800);
	W(slot) = s->toast;
	if (SWAP(&s->message, WAITING, NOT_WAITING)) { /* nothing came */
		if (is_busy(W(iface)))
			tell(s, page, item, s->text_late);
		return result;
	}
	while (s->message != ARRIVED)
		lv2(SYS_USLEEP, 1000, 0, 0, 0, 0, 0);
	s->message = NOT_WAITING;
	tell(s, page, item, 0);
	return result;
}

/* ---- picks ---- */

/* saves a pick of a "?key:" or "?show:" line */
static __attribute__((noinline)) void save_setting(struct state *s, u32 pick)
{
	const char *entry = s->file + 6; /* behind "?show:" */

	if (s->kind != SHOW_FIELD) {
		char key[KEYMAX], value[64];

		value[0] = 0;
		place_of_setting(s, s->file + 5, key, value, pick);
		key_set(s->settings, key, value);
		return;
	}
	{
		char text[2][560]; /* corner, banner */
		int i, k = field_of(entry), len = 0;

		read_texts(s, text[0], text[1]);
		while (entry[len])
			len++;
		for (i = 0; i < 2; i++)
			if (has_field(text[i], k) != (int)(pick >> i & 1)) {
				int n = 0;

				while (text[i][n])
					n++;
				if (!(pick >> i & 1))
					remove_field(text[i], k, entry);
				else if (n + 2 + len < 512)
					add_field(text[i], k, entry, !i);
				else
					continue;
				key_set(s->settings, i ? s->key_banner : s->key_corner, text[i]);
			}
	}
}

/*
 * X on a list of choices, or a pick in its menu. command: [0] number of the pick, [3] what happened: 0 = X,
 * 1 = only asks what the line would do, 2 = picked in the menu, 3 = Yes to our question; [4] what the page does next.
 * Returns the number of the plugin to load, or -1.
 */
static int choose(struct state *s, u64 item, u32 *command, const char *path)
{
	u32 fd, pick = command[0], i;
	char digits[2];
	const char *a;
	u64 n;

	if (command[3] == 2 || command[3] == 3) {
		if (pick >= s->count)
			return -1;
		if (s->kind == TOGGLE && pick == s->current) /* already so */
			return -1;
		if (command[3] == 2 && question(s, item, command, pick))
			return -1;
		if (s->kind == SAVED_NUMBER) {
			digits[0] = '0' + pick / 10;
			digits[1] = '0' + pick % 10;
			s->current = pick;
			if (!lv2(SYS_FS_OPEN, (u64)path, O_READ_WRITE, (u64)&fd, 0, 0, 0)) {
				lv2(SYS_FS_WRITE, fd, (u64)digits, 2, (u64)&n, 0, 0);
				lv2(SYS_FS_CLOSE, fd, 0, 0, 0, 0, 0);
				settings_changed();
			}
			show_value(s, item, ITEM_WIDGET(item));
		}
		if (s->kind >= SETTING) {
			save_setting(s, pick);
			s->current = pick;
			s->kind = SETTING;
			settings_changed();
			show_value(s, item, ITEM_WIDGET(item));
			if (!s->actions[pick]) {
				refresh_inputs(s);
				return -1;
			}
		}
		if ((a = (const char *)(u64)s->actions[pick]) && W(a) == FOUR('c', 'o', 'b', 'r')) { /* cobra:N=V */
			char cobra[64];

			a += 6;
			i = read_decimal(&a);
			a++;
			if (i >= 17 && i <= 22 && !cobra_settings(cobra)) {
				cobra[i] = read_decimal(&a);
				cobra[0] = 0;
				cobra[1] = COBRA_SIZE;
				lv2(SYS_COBRA, 0x7051, (u64)cobra, 0, 0, 0, 0);
				load(s, item);
				show_value(s, item, ITEM_WIDGET(item));
			}
			return -1;
		}
		if (a) { /* for the plugin: act() hands it over */
			for (i = 0; i < 62 && a[i]; i++)
				s->action[i] = a[i];
			s->action[i] = 0;
			s->action[63] = pick + 1;
			return (int)k_modid(item + 52, (u64)command);
		}
	} else if (command[3] != 1 && s->count) {
		/* Two choices and a question: only one of them changes anything, so the question comes at once. If the state is not known, both must do the same */
		if (!command[3] && s->count == 2
			&& (s->kind == TOGGLE
				|| (!s->kind && s->actions[0] && s->actions[1]
					&& same((const char *)(u64)s->actions[0], (const char *)(u64)s->actions[1])))
			&& question(s, item, command, !s->current))
			return -1;
		command[4] = 9; /* explore opens the item's side menu */
	}
	return -1;
}

/* the action of a line of type xmliboard */
int run(u64 item, u32 *command, struct state *s)
{
	const char *path;

	if ((path = load_input(s, item)))
		return edit(s, item, command, path);
	if ((path = load(s, item))) {
		trace(0x5e1e0000 | command[0], command[3]);
		return choose(s, item, command, path);
	}
	/* Sony's own: the Information Board. 0 use, 1 do not display, 2 display */
	trace(0x1b0a0000 | command[0], command[3]);
	if (command[3] != 1) {
		if (command[0] == 1)
			show(s, 0);
		else if (command[0] == 2 || s->off)
			show(s, 1);
		else
			open(s);
	}
	return -1;
}

/* a text of the firmware by name. sony: what the firmware has, empty if 4.93 lost it */
u16 *text(u16 *sony, const char *name, struct state *s)
{
	if ((u32)(u64)sony && *sony)
		return sony;
	if (W(name) == FOUR('m', 's', 'g', '_'))
		name = W(name + 4) == FOUR('o', 'p', 'e', 'r') ? s->text_use : W(name + 4) == FOUR('i', 'n', 'f', 'o') ? s->text_board : name;
	to_utf16(s->text, 64, name);
	return s->text;
}

/* ---- module-action lines, and the XMB over a running game ----
 *
 * In game (add_lines_in_game() in tools/patch_lines.py) Sony asks "you must quit the game" for every line that starts a plugin; the answer
 * hangs on the plugin, not on the line. A line with ingame = enable is let through: pressed() remembers the plugin such
 * a line asks for, quit() is Sony's test of the "must quit" bit. Lines without module_name do nothing.
 */
static u32 event_of(u64 command)
{
	return ((u32 *)command)[3];
}

/* replaces the action of module-action lines. Returns the number of the plugin to load, or -1 */
int pressed(u64 item, u64 command, struct state *s)
{
	const char *p = (const char *)(u64)(u32)k_attr(item, (u64)s->a_module_name, 0);
	int plugin;
	u32 result = (u32)k_attr(item, (u64)s->a_result, 0);

	s->ingame_plugin = 0;
	s->window_item = result && W(result) == FOUR('w', 'i', 'n', 'd') && event_of(command) != 1 ? item : 0;
	if (s->open_slot) { /* the normal XMB */
		if (event_of(command) == 0 && p && *p && question(s, item, (u32 *)command, 0))
			return -1;
		return (int)k_action(item, command);
	}
	if (!p || !*p)
		return -1;
	if (event_of(command) == 0 && question(s, item, (u32 *)command, 0))
		return -1;
	p = (const char *)(u64)(u32)k_attr(item, (u64)s->a_ingame, 0);
	plugin = (int)k_action(item, command);
	trace(0x9a3e0000 | (plugin & 0xffff), p ? W(p) : 0);
	if (p && W(p) == FOUR('e', 'n', 'a', 'b')) {
		if (plugin > 0)
			s->ingame_plugin = plugin;
	} else if (plugin == 29 || plugin == 52) /* the plugins tools/patch_ingame.py adds to the in-game list: a number it does not know, so that Sony's question comes */
		plugin = 43;
	return plugin;
}

/* flags of the plugin; command[0]: its number */
u64 quit(u64 flags, u32 *command, struct state *s)
{
	u32 allowed = s->ingame_plugin;

	s->ingame_plugin = 0;
	trace(0x9a3f0000 | (command[0] & 0xffff), flags);
	return allowed && command[0] == allowed ? 0 : flags & 0x1000;
}
