/*
 * App discovery for the extra XMB column.
 *
 * Runs inside explore_plugin, right before the XML of the column is loaded. It writes
 *
 *     /dev_hdd0/vsh/xmb_ext/column.xml
 *
 * which is the column's own menu, plus one line for each app at <!--APPS--> (or before the first </Items>).
 *
 * The column's own menu is the first of these that exists. Without one, the column holds only the apps.
 *     /dev_flash/vsh/resource/explore/xmb/category_custom.xml     a firmware that has this built in
 *     /dev_hdd0/vsh/xmb_ext/category_custom.xml                   copied there by install.py
 *
 * App menus:
 *     /dev_hdd0/game/<dir>/USRDIR/xmb_ext.xml                     comes and goes with the installed app
 *     /dev_hdd0/vsh/xmb_ext/apps/<name>.xml                       loose files
 *
 * An app gets one line: the first item of its view "root" (a link to another view is followed), with its table.
 * That line goes into a view of its own behind the column's root view. Its fields are written anew, never copied
 * as XML, so a broken file cannot damage the column. An app without a usable first item gets a folder with its
 * name, which holds its root view.
 *
 * Limits of code that is inserted into a Sony module: no imports, no global variables, no string literals.
 * All texts and buffers come in through pointers, see scan_stub.S.
 */

#include "lv2.h"

/* The texts. scan_stub.S holds them in the same order and with the same sizes. */
struct texts {
	/* places */
	char column_url[40];   /* start of our column's address */
	char game_dir[16];
	char app_menu[24];     /* behind game_dir/<dir> */
	char loose_dir[32];
	char own_menu[48];
	char column_xml[40];

	/* building blocks of column.xml */
	char marker[16];       /* <!--APPS--> */
	char items_close[16];
	char file_head[96];
	char link_key[56];     /* <Query ... key=" */
	char link_src[16];     /* " src="# */
	char tag_done[8];      /* "/> */
	char root_tail[24];
	char file_tail[16];
	char view_id[16];
	char view_table[40];
	char pair_key[16];
	char pair_string[16];
	char pair_done[24];
	char table_done[40];
	char put_class[16];
	char put_key[8];
	char put_attr[16];
	char put_src[8];

	char key_prefix[8];    /* ext_ */
	char root[8];
	char hash[8];
	char host[16];         /* xmb://localhost */

	/* what to look for in an app's file */
	char tag_query[8], tag_item[8], tag_items[8], tag_view[8], tag_table[8], tag_pair[8], tag_string[8];
	char view_close[8], table_close[16], pair_close[8], comment_open[8], comment_close[8];
	char id[8], key[8], attr[8], src[8], class[8], title[8], icon[8];

	/* an app without a usable first item */
	char icon0[16];        /* /ICON0.PNG */
	char default_icon[56];
	char str_noitem[16];
	char msg_empty[24];
	char folder_class[32];

	char needs[8];
	char put_needs[16];
	char flash_menu[56];
};

#define TEXT_MAX 24576

struct work {
	char path[320];
	u8 dirent[272];        /* type, length of the name, name */
	u8 stat[128];
	u64 count;             /* bytes read or written */
	u32 dir, out;
	u32 pending_len;
	u32 in;
	char pending[6000];    /* output that is not written yet */
	char text[TEXT_MAX + 8];
	char name[72];         /* key of the app: ext_<dir> */
	char value[128];
	char table_key[128];
	char src[1500];
	char class[72];
	char needs[128];
};
_Static_assert(sizeof(struct work) <= 36864, "SCAN_STATE_SIZE in tools/patch_explore.py");

static inline __attribute__((always_inline)) long lv2(u64 number, u64 a, u64 b, u64 c, u64 d, u64 e, u64 f)
{
	register u64 r11 __asm__("r11") = number;
	register u64 r3 __asm__("r3") = a;
	register u64 r4 __asm__("r4") = b;
	register u64 r5 __asm__("r5") = c;
	register u64 r6 __asm__("r6") = d;
	register u64 r7 __asm__("r7") = e;
	register u64 r8 __asm__("r8") = f;

	__asm__ volatile("sc"
		: "+r"(r11), "+r"(r3), "+r"(r4), "+r"(r5), "+r"(r6), "+r"(r7), "+r"(r8)
		:
		: "r0", "r9", "r10", "r12", "lr", "ctr", "xer", "cr0", "cr1", "cr5", "cr6", "cr7", "memory");
	return (int)r3;
}

#define NOINLINE static __attribute__((noinline))

/* ---- texts ---- */

/* copies a text and returns its end, so that more can follow */
static char *copy(char *to, const char *from)
{
	while ((*to = *from)) {
		to++;
		from++;
	}
	return to;
}

static int same(const char *a, const char *b)
{
	while (*a && *a == *b)
		a++, b++;
	return *a == *b;
}

/* ---- output ---- */

NOINLINE void flush(struct work *w)
{
	if (w->pending_len)
		lv2(SYS_FS_WRITE, w->out, (u64)w->pending, w->pending_len, (u64)&w->count, 0, 0);
	w->pending_len = 0;
}

NOINLINE void put_bytes(struct work *w, const char *s, long n)
{
	if (n > (long)sizeof w->pending - (long)w->pending_len)
		flush(w);
	if (n > (long)sizeof w->pending) {
		lv2(SYS_FS_WRITE, w->out, (u64)s, n, (u64)&w->count, 0, 0);
		return;
	}
	while (n-- > 0)
		w->pending[w->pending_len++] = *s++;
}

NOINLINE void put(struct work *w, const char *s)
{
	long n = 0;

	while (s[n])
		n++;
	put_bytes(w, s, n);
}

/* ---- a small XML reader. Positions are offsets in text; from..to is the part to look at ---- */

/* where word starts, or -1 */
NOINLINE long find(const char *text, long from, long to, const char *word)
{
	for (; from < to; from++) {
		int k = 0;

		while (word[k] && from + k < to && text[from + k] == word[k])
			k++;
		if (!word[k])
			return from;
	}
	return -1;
}

/* the next start tag ("<Query"), or -1. Does not take "<Items" for "<Item" */
NOINLINE long find_tag(const char *text, long from, long to, const char *tag)
{
	int len = 0;

	while (tag[len])
		len++;
	for (; (from = find(text, from, to, tag)) >= 0; from++)
		if ((u8)text[from + len] <= ' ' || text[from + len] == '>' || text[from + len] == '/')
			return from;
	return -1;
}

/* Copies the value of an attribute of the tag at pos to out. Returns 0 if it is missing, too long or odd */
NOINLINE int get_attr(const char *text, long pos, long to, const char *name, char *out, int max)
{
	int len = 0, j;

	while (name[len])
		len++;
	out[0] = 0;

	for (pos++; pos < to && text[pos] != '>' && text[pos] != '<'; pos++) {
		if (text[pos] == '"' || text[pos] == '\'') { /* skip the value of another attribute */
			char quote = text[pos++];

			while (pos < to && text[pos] != quote)
				pos++;
			continue;
		}

		for (j = 0; j < len && text[pos + j] == name[j]; j++)
			;
		if (j < len || (u8)text[pos - 1] > ' ')
			continue;

		for (j = pos + len; j < to && (u8)text[j] <= ' '; j++)
			;
		if (text[j] != '=')
			continue;
		j++;
		while (j < to && (u8)text[j] <= ' ')
			j++;

		{
			char quote = text[j++];

			if (quote != '"' && quote != '\'')
				return 0;
			for (len = 0; j + len < to && text[j + len] != quote; len++) {
				if (len >= max - 1 || text[j + len] == '<' || text[j + len] == '"' || (u8)text[j + len] < ' ') {
					out[0] = 0;
					return 0;
				}
				out[len] = text[j + len];
			}
			if (j + len >= to) /* the quote is never closed */
				len = 0;
			out[len] = 0;
			return len;
		}
	}
	return 0;
}

/* The element with this tag whose attribute has this value: returns its start and sets *end, or returns -1 */
NOINLINE long find_element(struct work *w, long from, long to, const char *tag, const char *attr, const char *value, const char *close, long *end)
{
	const char *text = w->text;

	for (; (from = find_tag(text, from, to, tag)) >= 0; from++)
		if (get_attr(text, from, to, attr, w->class, sizeof w->class) && same(w->class, value)) {
			*end = find(text, from, to, close);
			if (*end >= 0)
				return from;
		}
	return -1;
}

/* ---- one app ---- */

NOINLINE void put_pair(const struct texts *t, struct work *w, const char *key, const char *value, long len)
{
	put(w, t->pair_key);
	put(w, key);
	put(w, t->pair_string);
	put_bytes(w, value, len);
	put(w, t->pair_done);
}

static long length(const char *s)
{
	long n = 0;

	while (s[n])
		n++;
	return n;
}

/*
 * Writes the view of one app: a table with the fields of its entry, and the one line that uses it.
 * w->path is the app's file, w->name its key. dir is the folder of an installed app, or 0 for a loose file.
 */
static void put_app_view(const struct texts *t, struct work *w, const char *dir)
{
	char *text = w->text;
	long size = 0, pos, next;
	long view_end = 0, table = 0, table_end = 0;
	long entry = -1;       /* the app's first item, -1 = not usable */
	int is_query = 0, hop;
	u32 fd;

	if (!lv2(SYS_FS_OPEN, (u64)w->path, O_READ, (u64)&fd, 0, 0, 0)) {
		if (!lv2(SYS_FS_READ, fd, (u64)text, TEXT_MAX, (u64)&w->count, 0, 0))
			size = w->count;
		lv2(SYS_FS_CLOSE, fd, 0, 0, 0, 0, 0);
	}
	text[size] = 0;

	/* blank out comments and zero bytes */
	for (pos = 0; (pos = find(text, pos, size, t->comment_open)) >= 0;) {
		next = find(text, pos + 4, size, t->comment_close);
		next = next < 0 ? size : next + 3;
		while (pos < next)
			text[pos++] = ' ';
	}
	for (pos = 0; pos < size; pos++)
		if (!text[pos])
			text[pos] = ' ';

	/* find the first item of the view "root". If it only links to another view, go on there */
	copy(w->value, t->root);
	w->needs[0] = 0;
	for (hop = 0; hop < 4; hop++) {
		entry = -1;
		if ((pos = find_element(w, 0, size, t->tag_view, t->id, w->value, t->view_close, &view_end)) < 0)
			break;
		if ((next = find_tag(text, pos, view_end, t->tag_items)) < 0)
			break;
		{
			long query = find_tag(text, next + 1, view_end, t->tag_query);
			long item = find_tag(text, next + 1, view_end, t->tag_item);

			is_query = query >= 0 && (item < 0 || query < item);
			next = is_query ? query : item;
		}
		if (next < 0)
			break;
		{ /* collect needs="..." of every link on the way */
			long len = length(w->needs);

			if (len)
				w->needs[len++] = ' ';
			get_attr(text, next, view_end, t->needs, w->needs + len, sizeof w->needs - len);
		}
		get_attr(text, next, view_end, t->src, w->src, sizeof w->src);
		if (get_attr(text, next, view_end, t->attr, w->table_key, sizeof w->table_key)
			&& (table = find_element(w, pos, view_end, t->tag_table, t->key, w->table_key, t->table_close, &table_end)) >= 0) {
			if (get_attr(text, next, view_end, t->class, w->class, sizeof w->class))
				entry = next;
			break;
		}
		if (w->src[0] != '#' || length(w->src) >= (long)sizeof w->value)
			break;
		copy(w->value, w->src + 1);
	}

	/* the table */
	put(w, t->view_id);
	put(w, w->name);
	put(w, t->view_table);
	if (entry >= 0)
		for (next = 0, pos = table + 1; (pos = find_tag(text, pos, table_end, t->tag_pair)) >= 0; pos++) {
			long pair_end = find(text, pos, table_end, t->pair_close), value;

			if (pair_end < 0)
				pair_end = table_end;
			if (!get_attr(text, pos, pair_end, t->key, w->value, sizeof w->value)
				|| (value = find_tag(text, pos + 1, pair_end, t->tag_string)) < 0
				|| text[value + 7] != '>')
				continue;
			for (value += 8, view_end = value; view_end < pair_end && text[view_end] != '<'; view_end++)
				;
			if (view_end < pair_end && view_end - value < 4000)
				put_pair(t, w, w->value, text + value, view_end - value);
		}
	else {
		char *p;

		put_pair(t, w, t->title, w->name + 4, length(w->name + 4));
		if (dir) {
			p = copy(w->value, t->game_dir);
			*p++ = '/';
			p = copy(p, dir);
			copy(p, t->icon0);
			if (!lv2(SYS_FS_STAT, (u64)w->value, (u64)w->stat, 0, 0, 0, 0))
				put_pair(t, w, t->icon, w->value, length(w->value));
			else
				dir = 0;
		}
		if (!dir)
			put_pair(t, w, t->icon, t->default_icon, length(t->default_icon));
		put_pair(t, w, t->str_noitem, t->msg_empty, length(t->msg_empty));
	}

	/* the line */
	put(w, t->table_done);
	put(w, entry >= 0 && !is_query ? t->tag_item : t->tag_query);
	put(w, t->put_class);
	put(w, entry >= 0 ? w->class : t->folder_class);
	put(w, t->put_key);
	put(w, w->name);
	put(w, t->put_attr);
	if (w->needs[0]) {
		put(w, t->put_needs);
		put(w, w->needs);
	}
	if (entry < 0 || w->src[0]) {
		put(w, t->put_src);
		if (entry < 0 || w->src[0] == '#') { /* a view of the app's own file */
			put(w, t->host);
			put(w, w->path);
		}
		if (entry < 0) {
			put(w, t->hash);
			put(w, t->root);
		} else
			put(w, w->src);
	}
	put(w, t->tag_done);
	put(w, t->root_tail);
}

/* ---- the column ---- */

/* Opens column.xml for writing. Folders that are missing are made first: a firmware that has this built in starts with an empty hard disk */
NOINLINE int create_column(const struct texts *t, struct work *w)
{
	long error = lv2(SYS_FS_OPEN, (u64)t->column_xml, O_WRITE_NEW, (u64)&w->out, 0666, 0, 0);

	if (!error)
		return 1;
	copy(w->path, t->column_xml);
	for (int i = 10; w->path[i]; i++) /* from /dev_hdd0/vsh on */
		if (w->path[i] == '/') {
			w->path[i] = 0;
			lv2(SYS_FS_MKDIR, (u64)w->path, 0777, 0, 0, 0, 0);
			w->path[i] = '/';
		}
	return !lv2(SYS_FS_OPEN, (u64)t->column_xml, O_WRITE_NEW, (u64)&w->out, 0666, 0, 0);
}

/* Called by scan_stub.S. url is the address of the column that is about to load */
void scan(const struct texts *t, struct work *w, const char *url)
{
	for (int i = 0; t->column_url[i]; i++) /* only for our column */
		if (url[i] != t->column_url[i])
			return;
	if (!create_column(t, w))
		return;

	/* the column's own menu up to the marker */
	long size = 0, marker = -1, root_end = 0;
	w->pending_len = 0;
	int has_menu = !lv2(SYS_FS_OPEN, (u64)t->flash_menu, O_READ, (u64)&w->in, 0, 0, 0)
		|| !lv2(SYS_FS_OPEN, (u64)t->own_menu, O_READ, (u64)&w->in, 0, 0, 0);
	if (has_menu) {
		if (!lv2(SYS_FS_READ, w->in, (u64)w->text, TEXT_MAX, (u64)&w->count, 0, 0))
			size = w->count;
		marker = find(w->text, 0, size, t->marker);
		if (marker < 0)
			marker = find(w->text, 0, size, t->items_close);
		if (marker < 0)
			marker = size;
		root_end = find(w->text, marker, size, t->view_close);
		root_end = root_end < 0 ? size : root_end + 7;
		put_bytes(w, w->text, marker);
	}
	if (!size)
		put(w, t->file_head);

	/* passes 0 and 1 write the lines of installed apps and loose files, passes 2 and 3 their views */
	for (int pass = 0; pass < 4; pass++) {
		int loose = pass & 1;
		const char *dir = loose ? t->loose_dir : t->game_dir;

		if (pass == 2) { /* the rest of the root view */
			if (size)
				put_bytes(w, w->text + marker, root_end - marker);
			else
				put(w, t->root_tail);
			flush(w);
		}
		if (lv2(SYS_FS_OPENDIR, (u64)dir, (u64)&w->dir, 0, 0, 0, 0))
			continue;
		for (int left = 2000; left; left--) {
			if (lv2(SYS_FS_READDIR, w->dir, (u64)w->dirent, (u64)&w->count, 0, 0, 0) || !w->count)
				break;

			/* only names that are safe in XML and in addresses */
			char *name = (char *)w->dirent + 2;
			int n = 0, ok = name[0] != '.';
			for (; name[n]; n++) {
				u8 c = name[n];

				if (!((c >= '0' && c <= '9') || ((c | 32) >= 'a' && (c | 32) <= 'z') || c == '_' || c == '-' || c == '.'))
					ok = 0;
			}
			if (!ok || n > 64)
				continue;
			if (loose && !(n > 4 && name[n - 4] == '.' && name[n - 3] == 'x' && name[n - 2] == 'm' && name[n - 1] == 'l'))
				continue;

			char *p = copy(w->path, dir);
			*p++ = '/';
			p = copy(p, name);
			if (!loose)
				copy(p, t->app_menu);
			if (lv2(SYS_FS_STAT, (u64)w->path, (u64)w->stat, 0, 0, 0, 0))
				continue;

			copy(copy(w->name, t->key_prefix), name);
			for (int i = 4; w->name[i]; i++) /* a dot in a key makes the XMB drop the entry */
				if (w->name[i] == '.')
					w->name[i] = '_';

			if (pass < 2) {
				put(w, t->link_key);
				put(w, w->name);
				put(w, t->link_src);
				put(w, w->name);
				put(w, t->tag_done);
			} else
				put_app_view(t, w, loose ? 0 : name);
		}
		lv2(SYS_FS_CLOSEDIR, w->dir, 0, 0, 0, 0, 0);
	}

	/* the rest of the own menu. w->text was used for the apps' files, so it is read again */
	if (!size)
		put(w, t->file_tail);
	flush(w);
	if (size && !lv2(SYS_FS_LSEEK, w->in, root_end, 0, (u64)&w->count, 0, 0))
		for (int k = 0; k < 64; k++) {
			if (lv2(SYS_FS_READ, w->in, (u64)w->text, TEXT_MAX, (u64)&w->count, 0, 0) || !w->count)
				break;
			put_bytes(w, w->text, w->count);
			flush(w);
		}
	if (has_menu)
		lv2(SYS_FS_CLOSE, w->in, 0, 0, 0, 0, 0);
	lv2(SYS_FS_CLOSE, w->out, 0, 0, 0, 0, 0);
}
