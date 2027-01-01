/*
 * needs="WORD WORD|WORD" on an <Item> or <Query>: the line exists only on consoles that have all of it
 * (| = one of these). Runs inside explore_plugin where it reads the attributes of a line (needs_stub.S).
 *
 * Where the answers come from:
 *   hdmi, wifi, card slots  vsh, which keeps them for Sony's own System Settings: xsetting 0x0af1f161, method +8,
 *                           seven words (sysconf_plugin leaves out "Control for HDMI" the same way)
 *   nor, nand               as xai_plugin tells them apart
 *   fat, slim, superslim    the platform ID
 *   region, kind            the product code, as vsh asks for it; the answer holds no number of this console
 *
 * What cannot be read counts as there. A word we do not know counts as missing.
 * No imports, no TOC, no globals.
 */
#include "lv2.h"

#define W(a) (*(volatile u32 *)(u64)(u32)(u64)(a))

/* Order as in needs_stub.S: 0..5 = vsh's words, nor, nand, fat, slim, superslim, product codes 0x81 to 0x8f, cex, arcade */
enum { FLASH = 6, MODEL = 8, CODE = 11, CEX = 26, ARCADE, WORDS };

/* calls a function by its address and TOC */
extern u64 far(u64 code, u64 toc, u64 arg);

#ifdef FAKE /* test: bit n = the console has word n */
static u32 has(int word)
{
	return FAKE >> word & 1;
}
#else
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

static int lv2(u64 number, u64 a, void *b)
{
#ifdef FAKEID /* test: platform ID "Cok" + this letter */
	if (number == SYS_GET_PLATFORM_ID) {
		volatile u8 *c = (void *)a;

		c[8] = 0x40;
		c[9] = 'C';
		c[10] = 'o';
		c[11] = 'k';
		c[12] = FAKEID;
		c[13] = '1';
		c[14] = '0';
		return 0;
	}
#endif
#ifdef FAKECODE /* test: this product code */
	if (number == SYS_APPLIANCE_INFO) {
		volatile u8 *c = b;

		c[1] = 1;
		c[3] = FAKECODE;
		c[5] = 2;
		c[7] = 6;
		return 0;
	}
#endif
	register u64 r3 asm("3") = a;
	register u64 r4 asm("4") = (u64)b;
	register u64 r11 asm("11") = number;

	asm volatile("sc"
		: "+r"(r3), "+r"(r4), "+r"(r11)
		:
		: "0", "5", "6", "7", "8", "9", "10", "12", "ctr", "lr", "cr0", "cr1", "cr5", "cr6", "cr7", "xer", "memory");
	return (int)r3;
}

static u32 has(int word)
{
	volatile u64 answer[4];
	volatile u32 *words = (volatile u32 *)answer;
	volatile u8 *bytes = (volatile u8 *)answer;
	u32 d;
	int i;

	for (i = 0; i < 4; i++)
		answer[i] = 0;

	if (word < FLASH) { /* what Sony's settings know */
		if (!(d = export(FOUR('x', 's', 'e', 't'), 0x0af1f161)) || !(d = (u32)far(W(d), W(d + 4), 0)))
			return 1;
		d = W(d + 8);
		return (int)far(W(d), W(d + 4), (u64)answer) || words[word];
	}
	if (word < MODEL) /* 1 = NAND */
		return lv2(SYS_FLASH_INFO, (u64)answer, 0) || (bytes[0] & 1) == word - FLASH;

	if (word >= CODE) { /* four half words, the second one is the product code */
		if (lv2(SYS_APPLIANCE_INFO, 0x19004, (void *)answer))
			return 1;
		d = bytes[2] << 8 | bytes[3];
		return word == CEX ? d - 0x83 < 13 : d == (word == ARCADE ? 0xa0 : 0x81 + word - CODE);
	}

	/* The platform ID stands at +9: "CokF10". Its fourth letter is the chassis: 14 and B..F are fat ones, G..K slim, from M on super slim */
	if (lv2(SYS_GET_PLATFORM_ID, (u64)answer, 0) || bytes[9] != 'C' || bytes[10] != 'o' || bytes[11] != 'k')
		return 1;
	return (bytes[12] < 'G' ? 0 : bytes[12] < 'M' ? 1 : 2) == word - MODEL;
}
#endif

/* 1: show the line. names: the words of needs_stub.S, t: the value of needs="..." */
int needs(const char (*names)[16], const char *t)
{
	for (;;) { /* one group a round: words with | between them */
		int k, j, ok = 0;

		while (*t == ' ' || *t == ',')
			t++;
		if (!*t)
			return 1;
		for (;; t++) {
			for (k = 0; k < WORDS; k++) {
				for (j = 0; names[k][j] && t[j] == names[k][j]; j++)
					;
				if (!names[k][j] && (!t[j] || t[j] == ' ' || t[j] == ',' || t[j] == '|'))
					break;
			}
			if (k < WORDS && !ok)
				ok = has(k);
			while (*t && *t != ' ' && *t != ',' && *t != '|')
				t++;
			if (*t != '|')
				break;
		}
		if (!ok)
			return 0;
	}
}
