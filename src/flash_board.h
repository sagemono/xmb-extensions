/*
 * The Information Board: one Flash window on the XMB, through explore's own player manager.
 *
 * add() registers us. The manager loads faust_widget when it may run and calls ready(), and stopping() before it
 * unloads. action() handles module_action "xmb_ext:infoboard" of items with module_name explore_plugin: it opens the
 * board and gives it the controller, as Sony's player does (input focus on its widget, so the XMB does not react).
 * key() turns buttons into the keys the board's script listens to.
 */

/* codes of the player's keys */
enum { GROW = 160, SHRINK = 161, ENTER = 13, BACK = 37, UP = 38, DOWN = 40 };
/* what the board shows: state.mode */
enum { LIST = 0, DETAILS };
/* buttons */
enum { PAD_UP = 1, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_X = 0x1b, PAD_O };

/* "Do Not Display" = this file exists. Then the player is not even loaded */
static long off_file(struct state *s, int flags, u32 *fd)
{
	return lv2(SYS_FS_OPEN, (u64)s->off_file, flags, (u64)fd, 0666, 0, 0);
}

/*
 * The player's load and unload jobs normally go into explore's general job queue. Memory Card Utility and others put
 * a job in there that ends only when their plugin has loaded, and that plugin waits until the player is gone: a
 * deadlock, the clock spins forever. So the player gets a queue of its own (queue_stub), made here and freed where
 * explore frees its queues.
 */
void queue_end(struct state *s)
{
	int i;
	u32 queue = s->queue;

	if (!queue)
		return;
	s->queue = 0;
	for (i = 0; i < 200 && (u32)k_qbusy(queue); i++)
		lv2(SYS_USLEEP, 1000, 0, 0, 0, 0, 0);
	k_qfree(queue);
}

void add(struct state *s)
{
	u32 fd;

	if (!s->queue)
		s->queue = (u32)k_queue();
	if (s->added || s->off)
		return;
	if (!off_file(s, O_READ, &fd)) {
		lv2(SYS_FS_CLOSE, fd, 0, 0, 0, 0, 0);
		s->off = 1;
		return;
	}
	s->added = 1;
	k_add((u64)s);
	k_block(0);
}

/* ---- keys ----
 *
 * The player has no export for keys, so send() queues its own message type 7 with its internal functions, found from
 * the address of its "open" (4.93 only, checked).
 */
#define PLAYER_TOC(s) W(W((s)->open_slot) + 4)

/*
 * Codes 33..126 are typed characters for the player: its table turns 38 into the key of '&'. Give it a copy of that
 * table in which 37..40 stay the arrow keys; only key messages use it. stopping() puts Sony's back.
 */
#define KEYTABLE(s) (PLAYER_TOC(s) - 0x6030)

static void arrow_keys(struct state *s)
{
	u32 var = KEYTABLE(s), table = W(var);
	int i;

	if (table == (u32)(u64)s->keys)
		return;
	if (W(table) != 49 || W(table + 4 * (126 - 33)) != 192) {
		trace(0xbad1, table);
		return;
	}
	for (i = 0; i < 94; i++)
		s->keys[i] = i >= 37 - 33 && i <= 40 - 33 ? i + 33 : W(table + 4 * i);
	s->sony_keys = table;
	W(var) = (u32)(u64)s->keys;
}

/* The player's "go to this address" would load the address into the board. Its descriptor now leads to nav(), which hands the address to Sony's own opener (browser, Store) */
static void take_links(struct state *s)
{
	u32 desc = PLAYER_TOC(s) - 0xdc60;

	if (s->sony_nav[0])
		return;
	if (W(desc) != W(W(s->open_slot)) - 0x4c90 + 0x1b8948) {
		trace(0xbad2, W(desc));
		return;
	}
	s->sony_nav[0] = W(desc);
	s->sony_nav[1] = W(desc + 4);
	W(desc + 4) = W(s->nav_handler + 4);
	W(desc) = W(s->nav_handler);
}

int nav(u64 player, const char *url, struct state *s)
{
	trace(0x11111111, W(url));
	if (!s->focused)
		return 1;
	k_launch((u64)url, 0);
	return 1;
}

static void send(struct state *s, u32 down, u32 code)
{
	u32 desc = W(s->open_slot), toc = W(desc + 4), module = W(desc) - 0x4c90, instance = W(s->board + 656);
	u64 message[8];
	char number[4];
	int i;

	/* the first instructions of the functions called below */
	if (!instance || W(module + 0x27fc) != 0x7c691b78 || W(module + 0x42e4) != 0xf821fee1
		|| W(module + 0x8808) != 0xf821ff51 || W(module + 0x38a4) != 0x38630004) {
		trace(0xbad, desc);
		return;
	}
	arrow_keys(s);
	if (code > 99)
		number[0] = '0' + code / 100, number[1] = '0' + code / 10 % 10, number[2] = '0' + code % 10, number[3] = 0;
	else
		number[0] = '0' + code / 10, number[1] = '0' + code % 10, number[2] = 0;

	k_far(module + 0x27fc, toc, (u64)message, 7, 0);          /* new message */
	for (i = 0; i < 5; i++)                                   /* its fields: onoff, code, ctrl, shift, alt */
		k_far(module + 0x42e4, toc, (u64)message, (u64)s->word[i], i == 1 ? (u64)number : (u64)s->digit[i == 0 && down]);
	k_far(module + 0x8808, toc, instance + 88, (u64)message, 0); /* queue it */
	k_far(module + 0x38a4, toc, (u64)message, 0, 0);          /* free it */
}

static void tap(struct state *s, u32 code)
{
	send(s, 1, code);
	send(s, 0, code);
}

static u64 now(void)
{
	u64 t;

	asm volatile("mftb %0" : "=r"(t));
	return t;
}

/* ---- opening and closing ---- */

static void blur(struct state *s)
{
	u64 board = s->board;

	if (!s->focused)
		return;
	s->focused = 0;
	if (s->old_focus)
		k_method(s->old_focus, M_FOCUS, 0, 1, 0, 0, 0);
	W(board + 36) &= ~0xf0;
	k_seth(board, 0x10001, 0, 0);
}

static void open(struct state *s)
{
	u64 board = s->board;

	trace(0xac7, board);
	if (!board || s->focused)
		return;
	W(board + 36) |= 0xf0;
	k_seth(board, 0x10001, s->key_handler, 0);
	s->old_focus = (u32)k_getfocus();
	k_method(board, M_FOCUS, 0, 0, 0, 0, 0);
	s->focused = 1;
	s->mode = LIST;
	s->since = now();
	tap(s, GROW);
}

/* an action of explore_plugin. 1: it was ours */
int action(const char *a, struct state *s)
{
	if (!a || W(a) != FOUR('x', 'm', 'b', '_') || W(a + 4) != FOUR('e', 'x', 't', ':') || W(a + 8) != FOUR('i', 'n', 'f', 'o'))
		return 0;
	open(s);
	return 1;
}

/*
 * event[2]: button, bit 24 = held down (repeat).
 * The script's country choice (key 85) is left out: it saves the choice and restarts through xcb://Widget..., which
 * only Sony's old widget board answered.
 */
void key(u64 widget, u32 *event, struct state *s)
{
	u32 button = event[2] & 0xff, held = event[2] >> 24 & 1;

	trace(event[1], event[2]);
	if (button == PAD_UP || button == PAD_DOWN) {
		tap(s, button == PAD_UP ? UP : DOWN);
		return;
	}
	if (button != PAD_X && button != PAD_O && button != PAD_LEFT && button != PAD_RIGHT) { /* not ours: pass on, as Sony's player does */
		event[1] = (event[1] & ~0xf0000) | 0x40000;
		return;
	}
	if (held || now() - s->since < SECOND / 10 * 4) /* the script is still changing screens and would miss the key */
		return;
	s->since = now();
	if (button == PAD_X || button == PAD_RIGHT) {
		if (s->mode == LIST) {
			tap(s, ENTER);
			s->mode = DETAILS;
		} else if (s->sony_nav[0]) /* in an article: its link, if it has one (nav) */
			tap(s, ENTER);
	} else if (s->mode != LIST) {
		tap(s, BACK);
		s->mode = LIST;
	} else if (button == PAD_O) {
		tap(s, SHRINK);
		blur(s);
	}
}

#define VEC(v) ((u64)(v)[0] << 32 | (v)[1]), ((u64)(v)[2] << 32 | (v)[3])

/* the player is loaded: make the window */
void ready(struct state *s)
{
	s->player_up = 1;
	if (s->off)
		return;

	u64 page = (u32)k_view((u64)s->view);
	if (page)
		page = (u32)k_widget(page, (u64)s->page);
	if (!page || s->board)
		return;

	u64 board = (u32)k_alloc(660);
	if (!board)
		return;
	k_new(board, page, (u64)s->size);
	k_name(board, (u64)s->widget_name);
	s->board = (u32)board;
	/* Place (x right, y up, from the page's centre) and size; a new window is 0x0. 0x792: number of vsh's layout table that keeps the board under the clock box in SD too (corner.c) */
	k_method(board, M_PLACE, 0x60000, 0x50792, 0, VEC(s->pos));
	k_method(board, M_SIZE, 0x50000, 0x50000, 0, VEC(s->dim));
	take_links(s);
	k_open(board, (u64)s->base, (u64)s->url);
	k_pause(board, 0);
}

static void remove(struct state *s)
{
	if (!s->board)
		return;
	blur(s);
	if (s->sony_keys) {
		W(KEYTABLE(s)) = s->sony_keys;
		s->sony_keys = 0;
	}
	if (s->sony_nav[0]) {
		u32 desc = PLAYER_TOC(s) - 0xdc60;

		W(desc) = s->sony_nav[0];
		W(desc + 4) = s->sony_nav[1];
		s->sony_nav[0] = 0;
	}
	u64 board = s->board;
	s->board = 0;
	k_method(board, M_REMOVE, 0, 0, 0, 0, 0);
}

void stopping(struct state *s)
{
	s->player_up = 0;
	remove(s);
}

/* UTF-8 (up to three bytes a character) to UTF-16 */
static void to_utf16(u16 *out, int max, const char *in)
{
	int i;

	for (i = 0; i < max - 1 && *in; i++) {
		u32 c = (u8)*in++;

		if (c >= 0xe0 && in[0] && in[1]) {
			c = (c & 15) << 12 | (in[0] & 63) << 6 | (in[1] & 63);
			in += 2;
		} else if (c >= 0xc0 && *in)
			c = (c & 31) << 6 | (*in++ & 63);
		out[i] = c;
	}
	out[i] = 0;
}

/* ---- the line in the Network column ----
 *
 * Sony's own item type x-xmb/xmliboard (under the browser): 4.93 still has it with its triangle menu, only the widget
 * board plugin it talked to is gone. shown() answers which menu it gets, run() does what was chosen, text() supplies
 * the names that 4.93 lost.
 */
int shown(struct state *s)
{
	return !s->off;
}

static void show(struct state *s, int on)
{
	u32 fd;

	if (on) {
		lv2(SYS_FS_UNLINK, (u64)s->off_file, 0, 0, 0, 0, 0);
		s->off = 0;
		if (!s->added) {
			s->added = 1;
			k_add((u64)s);
			k_block(0);
		} else if (s->player_up)
			ready(s);
	} else {
		s->off = 1;
		if (!off_file(s, O_WRITE_NEW, &fd))
			lv2(SYS_FS_CLOSE, fd, 0, 0, 0, 0, 0);
		remove(s);
	}
}
