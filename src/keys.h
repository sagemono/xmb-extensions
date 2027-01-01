/*
 * The settings file, /dev_hdd0/vsh/xmb_ext/settings.txt: one "name=value" a line. The value is all that follows
 * the first "=". Lines that start with # are comments. The first line with a name counts.
 *
 * Needs KS(number, a, b, c, d) for system calls. No imports, no TOC, no limit to the size of the file; both
 * functions use less than 1 KB of stack.
 *
 * Saving writes settings.txt.new and then puts it in place of the old file. If the power fails in between, the
 * next keys_open() finishes that.
 */
#define KEYMAX 48

struct reader {
	u32 fd;
	int pos, filled;
	char buf[256];
};

/* the next character, -1 at the end */
static int next_char(struct reader *r)
{
	if (r->pos >= r->filled) {
		u64 got = 0;

		if (KS(SYS_FS_READ, r->fd, r->buf, sizeof r->buf, &got) || !got || got > sizeof r->buf)
			return -1;
		r->filled = got;
		r->pos = 0;
	}
	return (unsigned char)r->buf[r->pos++];
}

/* path + ".new" */
static void new_path(char *out, const char *path)
{
	int i = 0;

	while (path[i] && i < 80)
		out[i] = path[i], i++;
	out[i] = '.';
	out[i + 1] = 'n';
	out[i + 2] = 'e';
	out[i + 3] = 'w';
	out[i + 4] = 0;
}

static __attribute__((noinline)) int keys_open(struct reader *r, const char *path)
{
	char unfinished[88];

	r->pos = r->filled = 0;
	if (!KS(SYS_FS_OPEN, path, O_READ, &r->fd, 0))
		return 0;
	new_path(unfinished, path);
	KS(SYS_FS_RENAME, unfinished, path, 0, 0);
	return KS(SYS_FS_OPEN, path, O_READ, &r->fd, 0) != 0;
}

/* Reads the name at the start of a line, at most KEYMAX - 1 characters. Returns the character that ended it: '=' if it is a setting */
static int read_name(struct reader *r, char *out, int *len)
{
	int c = 0, n = 0;

	while (n < KEYMAX - 1 && (c = next_char(r)) >= 0 && c != '=' && c != '\n')
		out[n++] = c;
	out[n] = 0;
	*len = n;
	return n == KEYMAX - 1 ? 0 : c;
}

static int equal(const char *a, const char *b)
{
	while (*a && *a == *b)
		a++, b++;
	return *a == *b;
}

/*
 * Looks for several names at once. Bit i of the result: names[i] is there, with its value (at most max - 1 bytes)
 * in out[i]. The others are empty. -1: no file
 */
static __attribute__((noinline)) int key_get(const char *path, int count, const char **names, char **out, int max)
{
	struct reader r;
	char found[KEYMAX];
	int c = 0, i, k, len, got = 0;

	for (i = 0; i < count; i++)
		out[i][0] = 0;
	if (keys_open(&r, path))
		return -1;

	while (c >= 0) {
		c = read_name(&r, found, &len);
		if (c == '=') {
			i = 0;
			while (i < count && ((got >> i & 1) || !equal(found, names[i])))
				i++;
			k = 0;
			while ((c = next_char(&r)) >= 0 && c != '\n')
				if (i < count && k < max - 1 && c != '\r')
					out[i][k++] = c;
			if (i < count)
				out[i][k] = 0, got |= 1 << i;
		} else
			while (c >= 0 && c != '\n')
				c = next_char(&r);
	}
	KS(SYS_FS_CLOSE, r.fd, 0, 0, 0);
	return got;
}

#ifdef KEYS_WRITE
struct writer {
	u32 fd;
	int filled, failed;
	char buf[256];
};

static void flush(struct writer *w)
{
	u64 written = 0;

	if (w->filled && (KS(SYS_FS_WRITE, w->fd, w->buf, w->filled, &written) || written != (u64)w->filled))
		w->failed = 1;
	w->filled = 0;
}

static void put(struct writer *w, int c)
{
	w->buf[w->filled++] = c;
	if (w->filled == sizeof w->buf)
		flush(w);
}

static void put_text(struct writer *w, const char *s)
{
	while (*s)
		put(w, (unsigned char)*s++);
}

static void put_line(struct writer *w, const char *key, const char *value)
{
	put_text(w, key);
	put(w, '=');
	for (; *value; value++)
		if ((unsigned char)*value >= ' ')
			put(w, (unsigned char)*value);
	put(w, '\n');
}

/* Changes the line with this name, or adds one at the end. All other lines stay as they are. 0 = saved */
static __attribute__((noinline)) int key_set(const char *path, const char *key, const char *value)
{
	struct reader r;
	struct writer w;
	char found[KEYMAX], unfinished[88];
	int c = 0, len, done = 0, last = '\n';

	if (keys_open(&r, path)) { /* first use: there is an (empty) file before .new is begun */
		if (KS(SYS_FS_OPEN, path, O_WRITE_NEW, &r.fd, 0666))
			return -1;
		KS(SYS_FS_CLOSE, r.fd, 0, 0, 0);
		if (keys_open(&r, path))
			return -1;
	}
	new_path(unfinished, path);
	w.filled = w.failed = 0;
	if (KS(SYS_FS_OPEN, unfinished, O_WRITE_NEW, &w.fd, 0666)) {
		KS(SYS_FS_CLOSE, r.fd, 0, 0, 0);
		return -1;
	}

	while (c >= 0) {
		c = read_name(&r, found, &len);
		if (c == '=' && !done && equal(found, key)) {
			put_line(&w, key, value);
			done = 1;
			while ((c = next_char(&r)) >= 0 && c != '\n')
				;
			last = '\n';
			continue;
		}
		/* any other line is copied */
		put_text(&w, found);
		if (len)
			last = found[len - 1];
		if (c == 0)
			c = next_char(&r);
		for (; c >= 0; c = next_char(&r)) {
			put(&w, c);
			last = c;
			if (c == '\n')
				break;
		}
	}
	if (!done) {
		if (last != '\n')
			put(&w, '\n');
		put_line(&w, key, value);
	}

	flush(&w);
	KS(SYS_FS_CLOSE, r.fd, 0, 0, 0);
	if (KS(SYS_FS_CLOSE, w.fd, 0, 0, 0) || w.failed) { /* disk full: the old file stays */
		KS(SYS_FS_UNLINK, unfinished, 0, 0, 0);
		return -1;
	}
	KS(SYS_FS_UNLINK, path, 0, 0, 0);
	KS(SYS_FS_RENAME, unfinished, path, 0, 0);
	return 0;
}
#endif

/* ---- fields in the banner and corner texts: %cpu or %cpu%, capitals or not ---- */
enum { FROM, HOST, IP, CELL, RSX, FAN, DISK, UPTIME, PLACES };

/* the letters at p as a field, -1 if they are none. len: how many there are */
static int field_name(const char *p, int *len)
{
	u32 word = 0, c;
	int i = 0;

	while ((c = (unsigned char)p[i] | 32) - 'a' < 26)
		word = word << 8 | c, i++;
	*len = i;
	if (!i || i > 4)
		return -1;
	return word == FOUR('f', 'r', 'o', 'm') ? FROM
		: word == FOUR('h', 'o', 's', 't') ? HOST
		: word == FOUR(0, 0, 'i', 'p') ? IP
		: word == FOUR(0, 'c', 'p', 'u') ? CELL
		: word == FOUR(0, 'r', 's', 'x') ? RSX
		: word == FOUR(0, 'f', 'a', 'n') ? FAN
		: word == FOUR(0, 'h', 'd', 'd') ? DISK
		: word == FOUR(0, 0, 'u', 'p') ? UPTIME
		: -1;
}

/* p: behind the % sign. A second % belongs to the field, unless it starts the next one */
static __attribute__((noinline, unused)) int field(const char *p, int *len)
{
	int n, k = field_name(p, len);

	if (k >= 0 && p[*len] == '%' && field_name(p + *len + 1, &n) < 0)
		++*len;
	return k;
}
