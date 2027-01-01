/*
 * Status display of the normal XMB: the text in the corner, the banner under the clock, the charge of the
 * controller, and the margins of all of them. Runs inside xmb_plugin. No imports, no TOC.
 *
 * Both texts are lines of the settings file ("corner" and "banner", see keys.h) with fields such as %cpu. Sony's own
 * lines (Connected From / HostName / IP Address) are fields too. \n starts a new line in the corner, \uF880 is a
 * character by its number.
 *
 * Who calls what (corner_stub.S):
 *   corner()  on the thread that draws, about five times a second, right after Sony's code wrote the corner text.
 *             It only prints the last reading.
 *   worker()  a short thread with low priority, started by corner() at the chosen interval. Reads the settings when
 *             they changed, reads and publishes the sensors (sensors.h), and ends. If another program published a
 *             newer reading, it takes that one and leaves the sensors alone.
 *   unedge()  when the XMB goes away for a game.
 *   stop()    when the plugin is unloaded. Waits for a worker that is still at it.
 *   make()    retail (CEX) firmware only. It has no corner text and no timer for it: make() creates the text just
 *             like the D-PEX code does, on page_notification of "system_plugin".
 *   tick()    CEX only: the timer of that text, every 200 ms. Calls corner() with an empty text. The address and the
 *             name of the console then come from network() instead of Sony's lines.
 */
#include "sensors.h"
#include "config.h"
#define KS(n, a, b, c, d) lv2(n, a, b, c, d, 0)
#include "keys.h"

/* names of the settings, in the order of texts.key */
enum { CORNER, BANNER, UNIT, RATE, BATTERY, CLOCK, MARGIN, SETTINGS };

/* order and sizes as in corner_stub.S */
struct texts {
	char settings[40];
	char key[SETTINGS][16];
	char disk[12];
	char none[4];
	char adjust[12];       /* indi_adjust: the time and all signs next to it */
	char system[16];       /* system_plugin */
	char busy[12];         /* page_busy: the turning clock icon */
	char icon[3][20];
	char note[20];         /* page_notification */
	char ip_text[8];
};

/* Zero bytes in the data segment. corner_stub.S and tools/patch_xmb.py know the places of clock and tick_desc */
struct state {
	u32 worker_desc[2], thread_param[2];
	u64 thread;
	u32 running;
	volatile u32 done;
	volatile u32 reading;      /* as in sensors.h */
	u32 board;
	u32 clock;                 /* where xmb_plugin keeps the address of its clock object */
	u32 tick_desc;             /* descriptor of tick_stub, 0 on D-PEX */
	u32 used;
	u32 own_text;              /* CEX: our own corner text */
	u64 last;                  /* when the last worker started */
	const struct texts *t;
	u32 config;                /* event flag: the settings changed */
	volatile u32 reload;
	u32 free_mb;
	u32 since, width;          /* banner: how long the text has been standing, width of its box */
	u8 loading, renew, shown, cut;
	volatile u8 redo;
	u8 fields;                 /* bit n: field n is used */
	u8 fahrenheit, rate, ready;
	signed char have;          /* result of key_get(). One signed byte: with an eighth setting 0xff would read as -1 */
	u16 *block;                /* the texts of the banner */
	char sony_lines[128], net_lines[128];  /* number of the field + 128, text, and so on */
	char text[2][512];
	u16 buffer[512];
	u32 get_battery;           /* functions of other libraries, by their descriptors */
	u32 charge_text, charge_shown, looked;
	u32 get_width, charge_left;
	u32 moved[2], corner_text, canvas;
	u16 clock_margin, clock_margin_set;
	u16 corner_margin, corner_margin_set;
	u8 show_charge;
	u8 lit;
};
_Static_assert(__builtin_offsetof(struct state, clock) == 40 && __builtin_offsetof(struct state, tick_desc) == 44
	&& sizeof(struct state) <= 2960, "CORNER_STATE_SIZE in tools/patch_xmb.py");

/* Sony's functions in xmb_plugin; tools/patch_xmb.py puts their addresses in (CORNER_FUNCTIONS). Objects are 32 bit addresses */
extern u16 *k_texts(void);                        /* the block of banner texts */
extern void k_reload(u64 clock);                  /* reads that block again, in the background */
extern void k_next(u64, u64 clock);               /* the clock's answer to "the text has left the box" */
extern void k_color(u64, u64 colour);
extern void k_start(u64 text);                    /* measures the text and lets it run if it does not fit */
extern void k_drop(u64 text);
extern void k_free(u64 text);
extern void k_make(u64 clock);
extern u64 k_page(u64);
extern u64 k_view(u64 plugin_name);
extern u64 k_find(u64 view, u64 page_name, u64, u64, u64, u64, u64);
extern u64 k_widget(u64 page, u64 name, u64);
extern u64 k_alloc(u64 size);
extern u64 k_call(u64 object, u64 method, u64, u64);
extern void k_phtext(u64 memory, u64 parent, u64);
extern void k_name(u64 object, u64 name);
extern void k_rgb(u64 object, u64 colour);
extern void k_every(u64 object, u64 id, u64 desc);   /* timer */
extern void k_never(u64 object, u64 id);
extern void k_fade(u64 object, u64 colour, u64 time);
extern void k_string(u64 out, u64 utf16);
extern void k_unstring(u64 string);
extern void k_settext(u64 object, u64 string, u64);
extern void k_place(u64 object, u64 x_scale_base, u64 y_scale_base, u64, u64 x_y, u64);
extern u32 k_base(u64 number);
extern u32 k_scale(u64 number);
/* the same with a descriptor: functions found with export() */
extern u64 k_pad(u64 desc, u64 port, u64 out);
extern u64 k_net(u64 desc, u64 room, u64 out);
extern u32 k_left(u64 desc, u64 text, u32 gap);   /* -(width + gap) as the bits of a float */

#define W(a) (*(volatile u32 *)(u64)(u32)(a))
#define BYTE(a) (*(volatile u8 *)(u64)(a))

/* ---- helpers ---- */

INLINE u16 *put_text(u16 *out, const char *s)
{
	while (*s)
		*out++ = (u8)*s++;
	return out;
}

static u16 *put_number(u16 *out, u32 v)
{
	u16 digits[10];
	int n = 0;

	do {
		digits[n++] = '0' + v % 10;
		v /= 10;
	} while (v);
	while (n)
		*out++ = digits[--n];
	return out;
}

static int flag_open(u32 *id, u64 key, u32 how)
{
	struct flag_attr a;

	a.protocol = 2;
	a.shared = 0x100;
	a.key = key;
	a.flags = how;
	a.type = 0x20000;
	a.name = 0x786d625f73656e73ul;
	return lv2(SYS_EVENT_FLAG_CREATE, id, &a, 0, 0, 0);
}

/* ---- settings ---- */

#define EVEN 13 /* as much as there is between the clock icon and the box above it */

/* A distance: "edge" = EVEN, a number of pixels of a 1920 x 1080 picture, anything else = where Sony puts it. Returns distance + 1, 0 for Sony's */
static u32 distance(const char *p)
{
	u32 v = 0;

	if (*p == 'e')
		return EVEN + 1;
	if ((u8)(*p - '0') > 9)
		return 0;
	for (; (u8)(*p - '0') < 10 && v < 400; p++)
		v = v * 10 + *p - '0';
	return (v > 400 ? 400 : v) + 1;
}

static void settings(struct state *s)
{
	const struct texts *t = s->t;
	const char *names[SETTINGS], *p;
	char *out[SETTINGS], values[SETTINGS - UNIT][512];
	int i, n, f;
	u32 fields = 0, seconds = 0;
#define VALUE(setting) values[(setting) - UNIT]

	s->reload = 0;
	s->redo = 1;
	if (s->config) /* before reading: a pick made meanwhile is seen next time */
		lv2(SYS_EVENT_FLAG_CLEAR, s->config, 0, 0, 0, 0);

	for (i = 0; i < SETTINGS; i++)
		names[i] = t->key[i], out[i] = i < UNIT ? s->text[i] : values[i - UNIT];
	s->have = key_get(t->settings, SETTINGS, names, out, 512);

	for (i = 0; i < UNIT; i++) /* corner and banner: which fields do they use? */
		for (p = s->text[i]; *p; p++)
			if (*p == '%' && (f = field(p + 1, &n)) >= 0)
				fields |= 1 << f, p += n;
	s->fields = fields;

	s->fahrenheit = (VALUE(UNIT)[0] | 32) == 'f';
	for (p = VALUE(RATE); (u8)(*p - '0') < 10 && seconds < 100; p++)
		seconds = seconds * 10 + *p - '0';
	s->rate = seconds < 1 ? 4 : seconds > 60 ? 60 : seconds;
	s->show_charge = VALUE(BATTERY)[0] != 'o' || VALUE(BATTERY)[1] != 'f' ? VALUE(BATTERY)[0] == 'i' ? 1 : 2 : 0; /* off, icon, both */
	s->clock_margin = distance(VALUE(CLOCK));
	s->corner_margin = distance(VALUE(MARGIN));
	s->ready = 1;
}

/* ---- the worker thread ---- */

static void network(struct state *s);

void worker(struct state *s)
{
	u64 word = 0;

	if (!s->config) {
		u32 id = 0;

		if (!flag_open(&id, CONFIG_KEY, CREATE_IF_NEEDED))
			s->config = id;
	}
	if (s->reload)
		settings(s);

	if (s->fields & (1 << CELL | 1 << RSX | 1 << FAN)) {
		if (!s->board) {
			u32 id = 0;

			if (!flag_open(&id, BOARD_KEY, CREATE_IF_NEEDED))
				s->board = id;
		}
		if (s->board && lv2(SYS_EVENT_FLAG_GET, s->board, &word, 0, 0, 0))
			word = 0;
		if (fresh(word, 1) && (u32)word != s->reading && (word >> 8 & 0xff)) /* somebody else, such as webMAN, has just measured: use that */
			s->reading = word;
		else {
			u32 v = sensors();

			s->reading = v;
			if (s->board && publish(s->board, v)) /* board gone: made again next time */
				s->board = 0;
		}
	}
	if (s->tick_desc && s->fields & (1 << IP | 1 << HOST))
		network(s);
	if (s->fields & 1 << DISK) {
		u64 all = 0, left = 0;

		s->free_mb = lv2(SYS_FS_FREE_SPACE, s->t->disk, &all, &left, 0, 0) ? 0 : left >> 20;
	}

	__asm__ volatile("lwsync" ::: "memory");
	s->done = 1;
	for (;;)
		lv2(SYS_THREAD_EXIT, 0, 0, 0, 0, 0);
}

static u32 export(u32 lib, u32 id);

/* CEX: this console's address and name, as corner() would find them in the D-PEX text. Address: vsh "netctl_main" 0x9a528b81(room, text); name: request 60 or 59, as in the D-PEX code */
static void network(struct state *s)
{
	char text[32], *out = s->net_lines;
	u32 get_address;
	int i, request;
	struct {
		u64 at;
		u32 room;
	} arg;

	for (i = 0; i < 32; i++)
		text[i] = 0;
	*out++ = 128 + IP;
	if ((get_address = export(FOUR('n', 'e', 't', 'c'), 0x9a528b81))) {
		k_net(get_address, 16, (u64)text);
		for (i = 0; i < 16 && text[i] > ' '; i++)
			*out++ = text[i];
	}

	for (request = 60; request > 58; request--) {
		for (i = 0; i < 32; i++)
			text[i] = 0;
		arg.at = (u64)text;
		arg.room = 24;
		if (lv2(SYS_NET_INFO, request, &arg, 0, 0, 0) >= 0 && text[0])
			break;
	}
	*out++ = 128 + HOST;
	for (i = 0; i < 24 && text[i] >= ' '; i++)
		*out++ = text[i];
	*out = 0;
}

INLINE void collect(struct state *s)
{
	u64 result;

	lv2(SYS_THREAD_JOIN, s->thread, &result, 0, 0, 0);
	s->running = 0;
}

void stop(struct state *s)
{
	if (s->running)
		collect(s);
	if (s->block) /* the block outlives us: no old values in the in-game XMB */
		s->block[0] = 0;
	if (s->board) {
		lv2(SYS_EVENT_FLAG_DESTROY, s->board, 0, 0, 0, 0);
		s->board = 0;
	}
	if (s->config) {
		lv2(SYS_EVENT_FLAG_DESTROY, s->config, 0, 0, 0, 0);
		s->config = 0;
	}
}

/* ---- texts with fields ---- */

/* ticks in a second */
static u32 frequency(void)
{
	long r = lv2(SYS_TIMEBASE_FREQUENCY, 0, 0, 0, 0, 0);

	return r > 0 ? r : 79800000;
}

/* writes the value of a field and returns its end */
static __attribute__((noinline)) u16 *put_value(u16 *out, struct state *s, int field)
{
	u32 reading = s->reading, x;
	u16 *start = out;

	if (field < CELL) { /* from Sony's text */
		const char *p = s->sony_lines;
		int i;

		while (*p && (u8)*p != 128 + field)
			p++;
		if (*p)
			for (p++, i = 0; (u8)*p >= ' ' && (u8)*p < 128 && i < 64; i++)
				*out++ = (u8)*p++;
		return out;
	}
	if (field == CELL || field == RSX) {
		x = (field == CELL ? reading >> 24 : reading >> 16) & 0xff;
		if (x) {
			out = put_number(out, s->fahrenheit ? (x * 9 + 2) / 5 + 32 : x);
			*out++ = 0xb0; /* ° */
			*out++ = s->fahrenheit ? 'F' : 'C';
		}
	} else if (field == FAN) {
		x = (reading >> 8) & 0xff;
		if (x) {
			out = put_number(out, (x * 100 + 127) / 255);
			*out++ = '%';
		}
	} else if (field == DISK) {
		if ((x = s->free_mb)) {
			int giga = x >> 10 != 0;

			out = put_number(out, giga ? x >> 10 : x);
			*out++ = ' ';
			*out++ = giga ? 'G' : 'M';
			*out++ = 'B';
		}
	} else { /* UPTIME: 1d 2h 03m */
		x = ticks() / frequency() / 60;
		if (x >= 1440) {
			out = put_number(out, x / 1440);
			*out++ = 'd';
			*out++ = ' ';
		}
		out = put_number(out, x / 60 % 24);
		*out++ = 'h';
		*out++ = ' ';
		x %= 60;
		*out++ = '0' + x / 10;
		*out++ = '0' + x % 10;
		*out++ = 'm';
	}
	return out == start ? put_text(out, s->t->none) : out;
}

/* \uF880: a character by its number, for those the keyboard does not have (Sony's buttons and icons). p: behind the u. 0 if it is none */
static int character_code(const char *p)
{
	int i, v = 0, c;

	for (i = 0; i < 4; i++) {
		c = (u8)p[i];
		c = (u8)(c - '0') < 10 ? c - '0' : (u8)((c | 32) - 'a') < 6 ? (c | 32) - 'a' + 10 : -1;
		if (c < 0)
			return 0;
		v = v << 4 | c;
	}
	return v;
}

/* a text of the settings, as UTF-16 with the fields filled in */
static void expand(u16 *out, int max, const char *p, struct state *s)
{
	u16 *end = out + max - 70; /* 70: longest value */
	int k, n;

	while (out < end && (u8)*p >= ' ') {
		u32 c = (u8)*p++;

		if (c == '%' && (k = field(p, &n)) >= 0) {
			p += n;
			out = put_value(out, s, k);
			continue;
		}
		if (c == '\\' && *p == 'n')
			p++, c = '\n';
		else if (c == '\\' && *p == 'u' && (k = character_code(p + 1)) >= ' ')
			p += 5, c = k;
		else if (c >= 0xe0 && p[0] && p[1]) {
			c = (c & 15) << 12 | (p[0] & 63) << 6 | (p[1] & 63);
			p += 2;
		} else if (c >= 0xc0 && *p)
			c = (c & 31) << 6 | (*p++ & 63);
		*out++ = c;
	}
	*out = 0;
}

/* ---- the banner ----
 *
 * It is Sony's own: the clock scrolls the texts of the shared block "xmb_plugin2" (512 texts of 81 characters, an
 * empty one ends the list). Firmware 4.93 still has all of that, but nothing fills the block any more.
 * tools/patch_xmb.py makes the banner run only when a text is wider than the box. A running text goes on to its end and
 * Sony's code then takes the next one (after a change of the settings it is cut off instead); one that stands still
 * is renewed or changed by banner().
 */
#define SLOTS 12
#define SLOT_SIZE 81
#define PAGE_SECONDS 6 /* for one of several texts that fit */

/* Puts the banner into the block, in pieces of at most 80 characters, cut between words. 1: something changed */
static int fill_block(struct state *s)
{
	u16 *from = s->buffer, *slot = s->block;
	int n, i, len, space, dirty = 0;

	expand(from, 512, s->text[BANNER], s);
	for (n = 0; *from && n < SLOTS; n++, slot += SLOT_SIZE) {
		for (len = space = 0; from[len] && len < SLOT_SIZE - 1; len++)
			if (from[len] <= ' ')
				space = len;
		if (from[len] > ' ' && space)
			len = space;
		for (i = 0; i < len; i++) {
			u32 c = from[i] < ' ' ? ' ' : from[i];

			if (slot[i] != c)
				slot[i] = c, dirty = 1;
		}
		if (slot[len])
			slot[len] = 0, dirty = 1;
		for (from += len; *from && *from <= ' '; from++)
			;
	}
	if (*slot)
		*slot = 0, dirty = 1;
	return dirty;
}

/* Sony's clock object */
#define CLOCK_JOB 16           /* its background job */
#define CLOCK_TEXT 52          /* the running text, or 0 */
#define CLOCK_NUMBER 56        /* number of the text in it */
#define CLOCK_LIST 76          /* start and end of the list, 28 bytes each */
/* the running text, made by vsh */
#define TEXT_MOVES 0x11
#define TEXT_BOX 0x18          /* width of the box */
#define TEXT_COLOUR 0x2c       /* while it runs. It is transparent before and after: Sony expects a second, fixed text there */

static void banner(struct state *s, u32 clock, u32 now)
{
	u32 text = W(clock + CLOCK_TEXT), count;

	if (s->loading && !W(clock + CLOCK_JOB)) {
		s->loading = 0;
		s->renew = 1;
		/* The settings changed while the old text runs: it could otherwise stay for up to two rounds. This is how the clock itself removes the text and makes a new one from the list */
		if (s->cut && text && BYTE(text + TEXT_MOVES)) {
			k_drop(text);
			k_free(text);
			W(clock + CLOCK_TEXT) = 0;
			k_make(clock);
			s->renew = 0;
			s->shown = 0;
			text = W(clock + CLOCK_TEXT);
		}
		s->cut = 0;
	}
	if (!text || BYTE(text + TEXT_MOVES)) {
		s->since = now;
		s->shown = 0;
		return;
	}

	/* it stands still */
	if (!s->shown)
		s->shown = 1, k_color(W(text), text + TEXT_COLOUR);
	if (W(text + TEXT_BOX) != s->width) /* signed in or out: it may fit now, or not any more */
		s->width = W(text + TEXT_BOX), s->renew = 1;
	count = (W(clock + CLOCK_LIST + 4) - W(clock + CLOCK_LIST)) / 28;
	if (count > 1 && now - s->since >= PAGE_SECONDS)
		s->renew = 0, s->since = now;
	else if (s->renew) /* the same one again, with its new text */
		s->renew = 0, W(clock + CLOCK_NUMBER) = W(clock + CLOCK_NUMBER) - 1;
	else
		return;
	k_next(1, clock);
	k_start(text);
}

/* ---- the charge of the controller ----
 *
 * Stands in the text "battery", a copy of Sony's clock text that tools/build_cfw.py puts left of the time.
 * It is the charge of the first controller that reports one, looked up once a second with the function behind Sony's
 * own display (vsh, library "sdk": getBattery(port, two bytes)). That asks lv2's HID manager (syscall 503, request 4)
 * for the last report of the controller and does not wait for the controller; Sony calls it while drawing too.
 */

/* a function that vsh exports. lib: first four letters of the library's name */
static u32 export(u32 lib, u32 id)
{
	u32 table = W(0x1008c) + 0x984, entry, i;

	for (; (entry = W(table)); table += 4)
		if (W(W(entry + 16)) == lib)
			for (i = 0; i < (W(entry + 4) & 0xffff); i++)
				if (W(W(entry + 20) + 4 * i) == id)
					return W(W(entry + 24) + 4 * i);
	return 0;
}

/*
 * Symbol << 16 | percent, 0: nothing to show.
 * First byte of the answer: 1 = on battery, then the second is 1 to 5; 0 = cable, then 1 = charging, 2 = full;
 * 2 = unknown. A DualShock 3 knows no finer steps, so the percentages are those of Linux' hid-sony.c.
 * Symbols: U+F8A7 to F8AA: 0 to 3 bars (as Sony: 1 and 2 = none), F8AB: moving bars.
 */
static u32 charge(struct state *s)
{
	int port;
	u8 answer[8];

	if (!s->get_battery && !(s->get_battery = export(FOUR('s', 'd', 'k', 0), 0x832304bc)))
		return 0;
	for (port = 0; port < 7; port++) {
		answer[0] = 2;
		answer[1] = 0;
		if ((u32)k_pad(s->get_battery, port, (u64)answer))
			continue;
#ifdef FAKEBAT /* test: all answers in turn */
		u32 i = ticks() / 79800000 / FAKEBAT % 8;
		answer[0] = i < 5 ? 1 : i < 7 ? 0 : 2;
		answer[1] = i < 5 ? i + 1 : i < 7 ? i - 4 : 0;
#endif
		if (answer[0] == 1 && (u8)(answer[1] - 1) < 5)
			return (0xf8a7u + (answer[1] > 2 ? answer[1] - 2 : 0)) << 16 | (answer[1] > 1 ? (answer[1] - 1) * 25 : 1);
		if (!answer[0] && answer[1] == 1)
			return 0xf8ab0000u;
		if (!answer[0] && answer[1] == 2)
			return 0xf8aa0064u;
	}
	return 0;
}

static void placed(struct state *s);
static int scaled(int pixels, int scale), whole(u32 bits);
static u32 real(int sixteenths);

#define GAP 14 /* between the charge and the time */

/*
 * Place: left of the time like Sony's own signs in that box, as far from it as the width of Sony's text says
 * ("paf" 0x65036474, PhText::GetTextWidth). Sony's sign for a new message stands 244 from the right end of the time
 * and the one for a chat 274: if one of them is on (bytes +65, +64 of the clock object) and the time is long
 * (12 hours with AM/PM), the percentage is left out.
 */
static void battery(struct state *s, u32 clock, u32 now)
{
	u32 value, text, page, left;
	u16 chars[8], *out = chars;
	u32 string[8];

	if (!s->ready || now == s->looked)
		return;
	s->looked = now;
	placed(s);
	if (!s->get_width && !(s->get_width = export(FOUR('p', 'a', 'f', 0), 0x65036474)))
		return;
	page = k_page(W(s->clock - 0x28));
	if (!page)
		return;
	text = k_widget(page, (u64)s->t->key[BATTERY], 0);
	page = k_widget(page, (u64)s->t->key[CLOCK], 0); /* from here on: the time */
	if (!text || !page)
		return;

	value = s->show_charge ? charge(s) : 0;
	left = k_left(s->get_width, page, real(scaled(GAP, 7)));
	if (s->show_charge == 1 || (W(clock + 64) >> 16 && whole((left & 0x7fffffff) + (4u << 23)) > scaled(144, 7)))
		value &= 0xffff0000;
	if (text != s->charge_text || left != s->charge_left)
		s->charge_left = left, k_place(text, 0, 0x70000, 0, (u64)left << 32 | 0xc1400000u, 0); /* as the time: -12 */
	if (text == s->charge_text && value == s->charge_shown)
		return;

	s->charge_text = text;
	s->charge_shown = value;
	if (value) {
		if (value & 0xffff) {
			out = put_number(out, value & 0xffff);
			*out++ = '%';
			*out++ = ' ';
		}
		*out++ = value >> 16;
	}
	*out = 0;
	k_string((u64)string, (u64)chars);
	k_settext(text, (u64)string, 0);
	k_unstring((u64)string);
}

/* ---- places ----
 *
 * vsh places things with numbers from two tables, /dev_flash/vsh/etc/layout_grid_table_*.txt (k_base) and
 * layout_factor_table_*.txt (k_scale). There is a pair for each canvas: 1920x1080, 1280x720, 640x480 (SD 4:3) and
 * 854x480 (SD 16:9), and vsh changes them while the XMB runs when another resolution is picked. A place is
 * {scale number << 16 | base number, distance}: vsh computes base + scale x distance, again after such a change.
 *
 * All distances below are sixteenths of a canvas pixel.
 */
enum {
	/* k_base */
	HALF_WIDTH = 12,
	HALF_HEIGHT = 13,
	ICON_X = 0x290,          /* the line on which the turning clock icon stands, inside the part of the picture that old TVs show */
	ICON_Y = 0x291,
	ICON_SIZE = 0x292,       /* 8/9 of it is drawn */
	/* k_scale. 0 = 1 */
	SCALE_HEIGHT = 5,        /* size of the canvas as part of 1080 lines */
	SCALE_WIDTH = 6,         /* ... of 1920 columns */
	SCALE_LETTERS = 7,
};
/* Sony's places */
#define CLOCK_X 0x70290
#define CLOCK_Y 0x70291
#define CLOCK_X_DISTANCE 26
#define CORNER_X 0x60000       /* ip_text hangs by its lower right corner: 820 and -465 from the middle */
#define CORNER_Y 0x50000
#define CORNER_PLACE ((u64)real(820 * 16) << 32 | real(-465 * 16))

/* the bits of a float -> whole number */
static int whole(u32 bits)
{
	int e = (int)(bits >> 23 & 255) - 127;

	return e < 0 || e > 22 ? 0 : ((bits & 0x7fffff) | 0x800000) >> (23 - e);
}

/* a base number in sixteenths (4 more in the exponent = x 16) */
static int base(int number)
{
	return whole(k_base(number) + (4u << 23));
}

/* pixels x a scale, in sixteenths */
static int scaled(int pixels, int scale)
{
	return pixels * whole(k_scale(scale) + (12u << 23)) >> 8;
}

/* sixteenths -> the bits of a float */
static u32 real(int v)
{
	u32 sign = 0, e = 146, m;

	if (!v)
		return 0;
	if (v < 0)
		sign = 1u << 31, v = -v;
	for (m = v; !(m >> 23); m <<= 1)
		e--;
	return sign | e << 23 | (m & 0x7fffff);
}

/* a distance of the settings: EVEN goes with the size of the letters, a number with the size of the picture */
static int margin(int setting, int scale)
{
	return scaled(setting - 1, setting == EVEN + 1 ? SCALE_LETTERS : scale);
}

#define NOT_MOVED 0x8000

/* The turning clock icon, page_busy of Sony's "system_plugin", which is also used outside the XMB. Moves its three parts to by - NOT_MOVED; by = -1 only looks for the page. Returns the page */
static u32 move_icons(struct state *s, int by)
{
	const struct texts *t = s->t;
	u32 i, part, page = 0, view = k_view((u64)t->system);

	if (view)
		page = k_find(view, (u64)t->busy, 0, 0, 0, 0, 0);
	if (page && by >= 0)
		for (i = 0; i < 3; i++)
			if ((part = k_widget(page, (u64)t->icon[i], 0)))
				k_place(part, i < 2 ? ICON_X : 0x294, i < 2 ? ICON_Y : 0x295, 0, (u64)real(by - NOT_MOVED) << 32, 0);
	return page;
}

/* the clock with all signs next to it, and the turning icon: both move by the same distance */
static void place_clock(struct state *s)
{
	int by = 0;
	u32 clock = k_page(W(s->clock - 0x28)), icon_page;

	if (clock)
		clock = k_widget(clock, (u64)s->t->adjust, 0);
	icon_page = move_icons(s, -1);
	if (!clock || !icon_page || (clock == s->moved[0] && icon_page == s->moved[1] && s->clock_margin == s->clock_margin_set))
		return;
	if (s->clock_margin)
		by = base(HALF_WIDTH) - base(ICON_X) - base(ICON_SIZE) * 4 / 9 - margin(s->clock_margin, SCALE_WIDTH);
	if (s->clock_margin || s->clock_margin_set) { /* not chosen and never moved: leave Sony's places alone */
		move_icons(s, by + NOT_MOVED);
		if (s->clock_margin)
			k_place(clock, ICON_X, CLOCK_Y, 0, (u64)real(by - scaled(CLOCK_X_DISTANCE, SCALE_LETTERS)) << 32, 0);
		else
			k_place(clock, CLOCK_X, CLOCK_Y, 0, (u64)real(-CLOCK_X_DISTANCE * 16) << 32, 0);
	}
	s->moved[0] = clock;
	s->moved[1] = icon_page;
	s->clock_margin_set = s->clock_margin;
}

static void place_corner(struct state *s)
{
	const struct texts *t = s->t;
	u32 text, page = 0, view = k_view((u64)t->system);

	if (view)
		page = k_find(view, (u64)t->note, 0, 0, 0, 0, 0);
	if (!page || !(text = k_widget(page, (u64)t->ip_text, 0)) || (text == s->corner_text && s->corner_margin == s->corner_margin_set))
		return;
	if (s->corner_margin) /* 2: empty space after the last letter */
		k_place(text, 0, 0, 0, (u64)real(base(HALF_WIDTH) - margin(s->corner_margin, SCALE_WIDTH) + scaled(2, SCALE_LETTERS)) << 32
			| real(margin(s->corner_margin, SCALE_HEIGHT) - base(HALF_HEIGHT)), 0);
	else if (s->corner_margin_set)
		k_place(text, CORNER_X, CORNER_Y, 0, CORNER_PLACE, 0);
	s->corner_text = text;
	s->corner_margin_set = s->corner_margin;
}

/* puts everything in its place, again when the resolution has changed: HALF_WIDTH differs in all four */
static void placed(struct state *s)
{
	u32 canvas = k_base(HALF_WIDTH);

	if (canvas != s->canvas)
		s->canvas = canvas, s->moved[0] = s->corner_text = s->charge_text = 0;
	place_clock(s);
	place_corner(s);
}

/* The XMB goes away for a game: Sony's turning icon back in its place, our own corner text (CEX) away */
#define TIMER_ID 5007
void unedge(struct state *s)
{
	if (s->t && s->clock_margin_set)
		move_icons(s, NOT_MOVED);
	s->moved[1] = s->corner_text = 0;
	if (s->own_text) {
		k_never(s->own_text, TIMER_ID);
		k_call(s->own_text, 0x10, 0, 0); /* remove */
		s->own_text = 0;
	}
}

/* ---- called by Sony's code ---- */

/* CEX: makes the corner text with the same calls as D-PEX xmb_plugin 0x1006c68 */
void make(const struct texts *t, struct state *s)
{
	u32 text, page = 0, view = k_view((u64)t->system), colour[4];
	volatile u32 *c = colour;

	c[0] = c[1] = c[2] = 0x3f800000; /* 1.0: white, transparent */
	c[3] = 0;
	s->t = t;
	if (view)
		page = k_find(view, (u64)t->note, 0, 0, 0, 0, 0);
	if (!page || s->own_text || !(text = k_alloc(676)))
		return;
	k_phtext(text, page, 0);
	k_name(text, (u64)t->ip_text);
	k_place(text, CORNER_X, CORNER_Y, 0, CORNER_PLACE, 0);
	k_call(text, 0xec, 0, 20);
	k_call(text, 0xa8, 18, 34);
	k_call(text, 0xa8, 49, 2);
	k_rgb(text, (u64)colour);
	k_call(text, 0xa8, 19, 112);
	k_call(text, 0xec, 1, 217);
	k_call(text, 0xa4, 56, 1);
	s->own_text = text;
	s->corner_text = s->lit = 0;
	k_every(text, TIMER_ID, s->tick_desc);
}

/* text: what Sony wrote, 512 characters of room. code, name: address of worker_stub and the name of its thread */
void corner(const struct texts *t, u16 *text, struct state *s, u32 code, const char *name)
{
	u64 now = ticks(), flag = 0;
	int build = 0, n = 0;
	u16 *p = text;

	s->t = t;
	if (s->running && s->done) {
		collect(s);
		build = 1;
		if (s->tick_desc)
			for (n = 0; n < 128; n++)
				s->sony_lines[n] = s->net_lines[n];
		n = 0;
	}
	if (!s->used || (s->config && !lv2(SYS_EVENT_FLAG_GET, s->config, &flag, 0, 0, 0) && (flag & 1)))
		s->reload = 1;
	if (!s->running && (!s->used || s->reload || now - s->last >= (u64)s->rate * frequency())) {
		s->used = 1;
		s->last = now;
		s->done = 0;
		s->worker_desc[0] = code;
		s->worker_desc[1] = 0;
		s->thread_param[0] = (u32)(u64)s->worker_desc;
		s->thread_param[1] = 0;
		/* priority 0xa00, 16 KB of stack, joinable */
		if (!lv2_call(SYS_THREAD_CREATE, (u64)&s->thread, (u64)s->thread_param, (u64)s, 0, 0xa00, 0x4000, 1, (u64)name)
			&& !lv2(SYS_THREAD_START, s->thread, 0, 0, 0, 0))
			s->running = 1;
	}

	while (n < 500 && text[n])
		n++;
	if (text[n])
		return;
	if (!s->tick_desc) { /* keep the values of Sony's lines */
		char *out = s->sony_lines, *end = out + sizeof s->sony_lines - 1;

		while (*p) {
			if (out < end)
				*out++ = 128 + (*p == 'C' ? FROM : *p == 'H' ? HOST : IP);
			while (*p && *p != '\n' && *p != ':')
				p++;
			if (*p == ':')
				p++;
			for (; *p && *p != '\n'; p++)
				if (out < end)
					*out++ = *p < 128 ? *p : '?';
			if (*p)
				p++;
		}
		*out = 0;
	}
	if (!s->ready)
		*text = 0;
	else if (s->have >= 0) /* without a settings file Sony's text stays */
		expand(text, 500, s->text[CORNER], s);

	u32 clock = W(s->clock);
	if (build) {
		if (!s->block)
			s->block = (u16 *)(u64)(u32)(u64)k_texts();
		if (s->block && fill_block(s) && clock) {
			k_reload(clock);
			s->loading = 1;
			s->cut |= s->redo;
		}
		s->redo = 0;
	}
	if (clock)
		battery(s, clock, now / frequency()), banner(s, clock, now / frequency());
}

/* CEX: the text's timer. The text comes and goes with the XMB, as on D-PEX (0x10048e4): 0.9 opaque while the XMB is on. Nothing else to do while it is transparent */
void tick(const struct texts *t, u64 text, struct state *s, u32 code, const char *name)
{
	u16 chars[512];
	u32 string[8], xmb = W(s->clock - 0x28), on = W(xmb + 0x524); /* +0x520: seconds a change takes */

	if ((u32)text != s->own_text)
		return;
	on = on & 0x1c0 && !(on & 0xe00);
	if (on != s->lit) {
		volatile u32 colour[4];

		colour[0] = colour[1] = colour[2] = 0x3f800000;
		colour[3] = on ? 0x3f666666 : 0;
		s->lit = on;
		k_fade(text, (u64)colour, W(xmb + 0x520));
	}
	if ((int)W(text + 300) <= 0x3dcccccd) /* less than 0.1 opaque */
		return;
	chars[0] = 0;
	corner(t, chars, s, code, name);
	k_string((u64)string, (u64)chars);
	k_settext(text, (u64)string, 0);
	k_unstring((u64)string);
}
