/*
 * What a list of choices is set to now: the first line of its file, "?SOURCE...". docs/REGISTER_YOUR_APP.md describes
 * all sources. The result is the number of the current choice, counted from 0; UNKNOWN is none of them.
 */
#define UNKNOWN 99

/* a hex number and the sign after it */
static u32 read_hex(const char **p)
{
	u32 v = 0, c;

	while ((c = (u8)**p) >= '0' && (c <= '9' || ((c | 32) >= 'a' && (c | 32) <= 'f'))) {
		v = v << 4 | ((c <= '9' ? c : c + 9) & 15);
		(*p)++;
	}
	if (**p)
		(*p)++;
	return v;
}

/* ---- where states come from ---- */

/* A word of the hypervisor's (in_lv2: the kernel's) own code. Both live in the first 8 MB. Below 0x9800 syscall 8 takes the number for a Cobra command */
static u32 peek(int in_lv2, u32 address)
{
	u64 v;

	if (address < (in_lv2 ? 0x1000 : 0x10000) || address >= 0x800000)
		return 0;
	v = in_lv2 ? (u64)lv2_long(SYS_LV2_PEEK, 0x8000000000000000 + (address & ~7), 0, 0, 0, 0, 0)
		: (u64)lv2_long(SYS_COBRA, address & ~7, 0, 0, 0, 0, 0);
	return address & 4 ? v : v >> 32;
}

/* A function that vsh exports. lib: first four letters of the library's name. The table of exports: as xai_plugin and webMAN find it */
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

/* A setting of the console, through "xsetting" of vsh. id: function that gives the interface, method: offset in its table */
static u32 console_setting(u32 id, u32 method, u32 arg, u32 with_arg)
{
	u32 desc = export(FOUR('x', 's', 'e', 't'), id), v[2] = { 0x7fffffff, 0 };

	if (!desc || !(desc = (u32)k_far(W(desc), W(desc + 4), 0, 0, 0)))
		return v[0];
	desc = W(desc + method);
	if (with_arg)
		k_far(W(desc), W(desc + 4), arg, (u64)v, 0);
	else
		k_far(W(desc), W(desc + 4), (u64)v, 0, 0);
	return v[0];
}

/* A byte of the system controller's memory. It answers slowly: kept for half a minute */
static u32 eeprom(struct state *s, u32 address)
{
	u32 i = address >> 4 & 3;
	u8 byte = 0;
	u64 t = now();

	if (s->eeprom_at[i] != address || t - s->eeprom_time[i] > SECOND * 30) {
		s->eeprom_value[i] = lv2(SYS_UPDATE_MANAGER, 0x600b, address, (u64)&byte, 0, 0, 0) ? 0x100 : byte;
		s->eeprom_at[i] = address;
		s->eeprom_time[i] = t;
	}
	return s->eeprom_value[i];
}

/* Cobra's settings, 24 bytes */
#define COBRA_SIZE 24
static int cobra_settings(char *out)
{
	int i;

	for (i = 0; i < COBRA_SIZE; i++)
		out[i] = 0;
	out[1] = COBRA_SIZE;
	return lv2(SYS_COBRA, 0x7050, (u64)out, 0, 0, 0, 0);
}

static u32 read_decimal(const char **p)
{
	u32 n = 0;

	while (**p >= '0' && **p <= '9')
		n = n * 10 + *(*p)++ - '0';
	return n;
}

/* ---- "?show:LABEL%field": a line of Status Display, in the texts "corner" and "banner" of the settings ---- */

/* is the field in this text? */
static int has_field(const char *text, int k)
{
	int n;

	for (; *text; text++)
		if (*text == '%' && field(text + 1, &n) == k)
			return 1;
	return 0;
}

static __attribute__((noinline)) void read_texts(struct state *s, char *corner, char *banner)
{
	const char *names[2] = { s->key_corner, s->key_banner };
	char *out[2] = { corner, banner };

	key_get(s->settings, 2, names, out, 512);
}

/* the field of an entry "LABEL%field" */
static int field_of(const char *entry)
{
	int n;

	while (*entry && *entry != '%')
		entry++;
	return *entry ? field(entry + 1, &n) : -1;
}

/* takes the field k out of a text, with its label and the space (or \n) in front of it */
static void remove_field(char *text, int k, const char *entry)
{
	int label = 0, i = 0, j, len, from, to, n;

	while (entry[label] && entry[label] != '%')
		label++;
	while (text[i]) {
		if (text[i] != '%' || field(text + i + 1, &n) != k) {
			i++;
			continue;
		}
		to = i + 1 + n;
		from = i;
		for (len = label; len >= 0 && len > label - 2; len--) { /* "CPU: " also takes "CPU:", the form used before */
			for (j = 0; j < len && i >= len && text[i - len + j] == entry[j]; j++)
				;
			if (j == len) {
				from = i - len;
				break;
			}
			if (!len || entry[len - 1] != ' ')
				break;
		}
		if (from > 1 && text[from - 1] == 'n' && text[from - 2] == '\\' && text[to] != ' ')
			from -= 2;
		else if (from && text[from - 1] == ' ')
			while (from && text[from - 1] == ' ')
				from--;
		else {
			while (text[to] == ' ')
				to++;
			if (!from && text[to] == '\\' && text[to + 1] == 'n')
				to += 2;
		}
		i = from;
		while ((text[from] = text[to]))
			from++, to++;
	}
}

/* puts it at the end. In the corner Sony's three lines stay lines and up to three of our values share one */
static void add_field(char *text, int k, const char *entry, int corner)
{
	int count = 0, i, n, f, only_ours = 1;
	char *last_line = text;

	for (i = 0; text[i]; i++)
		if (text[i] == '\\' && text[i + 1] == 'n')
			last_line = text + i + 2;
	for (; *last_line; last_line++)
		if (*last_line == '%' && (f = field(last_line + 1, &n)) >= 0)
			count++, only_ours &= f >= CELL;
	if (i) {
		if (corner && (k < CELL || !only_ours || !count || count > 2))
			text[i] = '\\', text[i + 1] = 'n';
		else
			text[i] = text[i + 1] = ' ';
		i += 2;
	}
	while (*entry)
		text[i++] = *entry++;
	text[i] = 0;
}

/* ---- finding the current choice ---- */

/* "NAME=A,B,C...": the place of the setting's value in this list. key: gets NAME. pick: if not 0, gets the value number n */
static __attribute__((noinline)) int place_of_setting(struct state *s, const char *p, char *key, char *pick, int n)
{
	char value[64];
	const char *name = key;
	char *out = value;
	int i, place = 0, found = UNKNOWN;

	for (i = 0; *p && *p != '=' && i < KEYMAX - 1;)
		key[i++] = *p++;
	key[i] = 0;
	key_get(s->settings, 1, &name, &out, 64);

	while (*p) {
		p++;
		if (pick && place == n) {
			for (i = 0; p[i] && p[i] != ',' && i < 63; i++)
				pick[i] = p[i];
			pick[i] = 0;
		}
		for (i = 0; p[i] && p[i] != ',' && p[i] == value[i]; i++)
			;
		if (!value[i] && (!p[i] || p[i] == ',') && found == UNKNOWN)
			found = place;
		place++;
		while (*p && *p != ',')
			p++;
	}
	return found;
}

/* "=A,B,C...": the place of v in this list of decimal numbers */
static u32 place_of_number(const char *p, u32 v)
{
	u32 k;

	for (k = 0; *p; k++) {
		p++;
		if (read_decimal(&p) == v)
			return k;
	}
	return UNKNOWN;
}

/* reads the line behind the "?" */
static u32 read_state(struct state *s, char *line)
{
	u32 len = 0, n = UNKNOWN, inverted = 0, source, v0, v1;
	long e;
	char end, buf[64];
	const char *p;

	if (*line == '!')
		line++, inverted = 1;
	while ((u8)line[len] >= ' ')
		len++;
	end = line[len];
	line[len] = 0;
	source = W(line);
	p = line + 4;

/* x is VALUE0 or VALUE1 of the line */
#define WHICH(x) (source = (x), source == v0 ? 0 : source == v1 ? 1 : UNKNOWN)

	if (*line == '/') { /* does it exist? */
		e = lv2(SYS_FS_STAT, (u64)line, (u64)buf, 0, 0, 0, 0);
		n = !e;
		if (e && e != (int)0x80010006) /* any other error than "not there" */
			n = UNKNOWN;
	} else if (source == FOUR('c', 'o', 'b', 'r')) { /* cobra:N or cobra:N=A,B,C */
		p += 2;
		v0 = read_decimal(&p);
		if (v0 < COBRA_SIZE && !cobra_settings(buf)) {
			n = (u8)buf[v0];
			if (*p == '=')
				n = place_of_number(p, n);
		}
	} else if (source == FOUR('l', 'v', '1', ':') || source == FOUR('l', 'v', '2', ':')) {
		u32 address = read_hex(&p);

		v0 = read_hex(&p);
		v1 = read_hex(&p);
		n = WHICH(peek(source == FOUR('l', 'v', '2', ':'), address));
	} else if (source == FOUR('l', 'v', '1', 'p')) { /* lv1p: looks for a page that starts with two known words */
		u32 word0, word1, offset, page, last;

		p++;
		word0 = read_hex(&p);
		word1 = read_hex(&p);
		offset = read_hex(&p);
		v0 = read_hex(&p);
		v1 = read_hex(&p);
		while (*p && n == UNKNOWN) {
			page = read_hex(&p);
			last = read_hex(&p);
			for (; page <= last; page += 0x1000)
				if (peek(0, page) == word0 && peek(0, page + 4) == word1) {
					n = WHICH(peek(0, page + offset));
					break;
				}
		}
	} else if (source == FOUR('s', 'e', 't', ':')) {
		u32 id = read_hex(&p), method = read_hex(&p);

		v0 = read_hex(&p);
		v1 = read_hex(&p);
		n = *p ? WHICH(console_setting(id, method, read_hex(&p), 1)) : WHICH(console_setting(id, method, 0, 0));
	} else if (source == FOUR('r', 'e', 'g', ':')) { /* xsetting's "load a number of the registry" */
		v0 = read_hex(&p);
		n = place_of_number(p - 1, console_setting(0xd0261d72, 0x14, v0, 1));
	} else if (source == FOUR('k', 'e', 'y', ':')) {
		char key[KEYMAX];

		n = place_of_setting(s, p, key, 0, 0);
	} else if (source == FOUR('s', 'h', 'o', 'w')) { /* bit 0: in the corner, bit 1: in the banner */
		char corner[512], banner[512];
		int k = field_of(p);

		read_texts(s, corner, banner);
		n = has_field(corner, k) | has_field(banner, k) << 1;
	} else if (source == FOUR('e', 'e', 'p', ':')) {
		u32 address = read_hex(&p);

		v0 = read_hex(&p);
		v1 = read_hex(&p);
		n = WHICH(eeprom(s, address));
	} else if (source == FOUR('p', 'l', 'u', ':')) { /* Cobra's slot of a plugin with this name, 7 = none. The 0 must stay: 1 unloads it */
		e = lv2(SYS_COBRA, 0x7777, 0x4f, (u64)p, 0, 0, 0);
		if (e > 0 && e < 8)
			n = e < 7;
	}
	line[len] = end;
	return inverted && n < 2 ? !n : n;
}
