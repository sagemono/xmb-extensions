/*
 * Live values in an item's second line. Runs inside explore_plugin where the "info" text of an XML item is turned
 * into the text Sony's XMB draws. Replaces {cpu_temp} {rsx_temp} {fan} {hdd_free}; anything else is passed on
 * unchanged. Evaluated each time the XMB builds the item. No imports, no TOC, no globals.
 */
#include "sensors.h"
#define KS(n, a, b, c, d) lv2(n, a, b, c, d, 0)
#include "keys.h"

enum { CPU_TEMP, RSX_TEMP, FAN_SPEED, HDD_FREE, VALUES };

/* order and sizes as in values_stub.S */
struct texts {
	char names[VALUES][12];
	char disk[16];
	char none[4];
	char settings[40];
	char unit[8];
};

#ifndef FAKEHOW
#define FAKEHOW IF_EXISTS
#endif

/* The last published reading. Reads the sensors itself only when nobody published one in the last 68 to 72 s (the longest interval of Status Display is 60 s) */
static __attribute__((noinline)) u32 reading(void)
{
	u32 id = 0;
	u64 word = 0;

	if (!board_open(&id, FAKEHOW)) {
		long error = lv2(SYS_EVENT_FLAG_GET, id, &word, 0, 0, 0);

		lv2(SYS_EVENT_FLAG_DESTROY, id, 0, 0, 0, 0);
		if (!error && fresh(word, 20))
			return word;
	}
#ifdef FAKEPUB /* test: act as another program that publishes 71, 70, 50% */
	if (!board_open(&id, CREATE_IF_NEEDED))
		publish(id, 71u << 24 | 70u << 16 | 128u << 8 | stamp());
#endif
	return sensors();
}

/* the choice made in Status Display */
INLINE int fahrenheit(const struct texts *t)
{
	char value[4];
	const char *name = t->unit;
	char *out = value;

	return key_get(t->settings, 1, &name, &out, 4) > 0 && (value[0] | 32) == 'f';
}

INLINE char *put_number(char *out, u64 v)
{
	char digits[20];
	int n = 0;

	do {
		digits[n++] = '0' + v % 10;
		v /= 10;
	} while (v && n < 20);
	while (n)
		*out++ = digits[--n];
	return out;
}

const char *values(const struct texts *t, char *out, const char *in, u64 size)
{
	int any = 0;

	for (int i = 0; in[i]; i++)
		if (in[i] == '{')
			any = 1;
	if (!any)
		return in; /* normal texts keep Sony's path */

	char *d = out, *end = out + size - 32;
	u32 v = 0;
	int have = 0, far = 0;

	while (*in) {
		if (d >= end)
			break;

		int id = -1, len = 0;
		if (*in == '{')
			for (int k = 0; k < VALUES; k++) {
				int j = 0;

				while (t->names[k][j] && in[1 + j] == t->names[k][j])
					j++;
				if (!t->names[k][j] && in[1 + j] == '}') {
					id = k;
					len = j + 2;
					break;
				}
			}
		if (id < 0) {
			*d++ = *in++;
			continue;
		}
		in += len;

		char *start = d;
		if (id < HDD_FREE && !have) {
			v = reading();
			have = 1;
			far = fahrenheit(t);
		}
		if (id < FAN_SPEED) {
			u32 degrees = (id ? v >> 16 : v >> 24) & 0xff;

			if (degrees) {
				d = put_number(d, far ? (degrees * 9 + 2) / 5 + 32 : degrees);
				*d++ = (char)0xc2; /* ° */
				*d++ = (char)0xb0;
				*d++ = far ? 'F' : 'C';
			}
		} else if (id == FAN_SPEED) {
			u32 speed = (v >> 8) & 0xff;

			if (speed) {
				d = put_number(d, (speed * 100 + 127) / 255);
				*d++ = '%';
			}
		} else {
			u64 all = 0, left = 0;

			if (!lv2(SYS_FS_FREE_SPACE, (u64)t->disk, (u64)&all, (u64)&left, 0, 0)) {
				int giga = (left >> 30) != 0;

				d = put_number(d, giga ? left >> 30 : left >> 20);
				*d++ = ' ';
				*d++ = giga ? 'G' : 'M';
				*d++ = 'B';
			}
		}
		if (d == start) /* not available */
			for (const char *p = t->none; *p;)
				*d++ = *p++;
	}
	while (d > out && *in && ((u8)d[-1] & 0xc0) == 0x80) /* cut short: no half character */
		d--;
	*d = 0;
	return out;
}
