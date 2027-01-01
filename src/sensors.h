/*
 * The sensor board: one 64 bit event flag that any code on the console can read without waiting for the system
 * controller (docs/SENSOR_BOARD.md).
 *
 * Low half:  CELL °C << 24 | RSX °C << 16 | fan (0-255) << 8 | time stamp (time base >> 28, one step = 3.4 s)
 * High half: the low half inverted. A word whose halves do not match is empty or being written.
 *
 * Reading a sensor itself can take long, so never do that on a thread that draws.
 */
#include "lv2.h"

#define INLINE static inline __attribute__((always_inline))
#define BOARD_KEY 0x584d424558540001ul /* "XMBEXT", 1 */

INLINE long lv2_call(u64 number, u64 a, u64 b, u64 c, u64 d, u64 e, u64 f, u64 g, u64 h)
{
	register u64 r11 __asm__("r11") = number;
	register u64 r3 __asm__("r3") = a;
	register u64 r4 __asm__("r4") = b;
	register u64 r5 __asm__("r5") = c;
	register u64 r6 __asm__("r6") = d;
	register u64 r7 __asm__("r7") = e;
	register u64 r8 __asm__("r8") = f;
	register u64 r9 __asm__("r9") = g;
	register u64 r10 __asm__("r10") = h;

	__asm__ volatile("sc"
		: "+r"(r11), "+r"(r3), "+r"(r4), "+r"(r5), "+r"(r6), "+r"(r7), "+r"(r8), "+r"(r9), "+r"(r10)
		:
		: "r0", "r12", "lr", "ctr", "xer", "cr0", "cr1", "cr5", "cr6", "cr7", "memory");
	return (int)r3;
}
#define lv2(n, a, b, c, d, e) lv2_call(n, (u64)(a), (u64)(b), (u64)(c), (u64)(d), (u64)(e), 0, 0, 0)

INLINE u64 ticks(void)
{
	u64 t;

	do
		__asm__ volatile("mftb %0" : "=r"(t));
	while (!(u32)t); /* a bug of the Cell: the low half can read as 0 */
	return t;
}

INLINE u32 stamp(void)
{
	return (ticks() >> 28) & 0xff;
}

struct flag_attr {
	u32 protocol, shared;
	u64 key;
	u32 flags, type;
	u64 name;
};

/* values for flag_attr.flags */
#define IF_EXISTS 2
#define CREATE_IF_NEEDED 3

INLINE long board_open(u32 *id, u32 how)
{
	struct flag_attr a;

	a.protocol = 2;
	a.shared = 0x100;
	a.key = BOARD_KEY;
	a.flags = how;
	a.type = 0x20000;
	a.name = 0x786d625f73656e73ul; /* "xmb_sens" */
	return lv2(SYS_EVENT_FLAG_CREATE, id, &a, 0, 0, 0);
}

/* the word is whole, and at most max to max + 1 steps old */
INLINE int fresh(u64 word, u32 max)
{
	return (u32)(word >> 32) == (u32)~word && ((stamp() - (u32)word) & 0xff) <= max;
}

INLINE int publish(u32 id, u32 reading)
{
	return lv2(SYS_EVENT_FLAG_CLEAR, id, 0, 0, 0, 0)
		|| lv2(SYS_EVENT_FLAG_SET, id, (u64)(u32)~reading << 32 | reading, 0, 0, 0);
}

/* Reads all three sensors. Slow: waits for the system controller */
INLINE u32 sensors(void)
{
#ifdef FAKE /* test: a slow sensor, the first value changes unless FAKE is odd */
	lv2(SYS_USLEEP, FAKE, 0, 0, 0, 0);
	return (60u + (FAKE & 1 ? 0 : stamp() & 15)) << 24 | 58u << 16 | 90u << 8 | stamp();
#endif
	u32 temperature[2] = { 0, 0 };
	for (int i = 0; i < 2; i++)
		if (lv2(SYS_GET_TEMPERATURE, i, &temperature[i], 0, 0, 0))
			temperature[i] = 0;

	u8 status = 0, mode = 0, speed = 0, unknown = 0;
	if (lv2(SYS_GET_FAN, 0, &status, &mode, &speed, &unknown))
		speed = 0;

	return (temperature[0] >> 24) << 24 | (temperature[1] >> 24) << 16 | (u32)speed << 8 | stamp();
}
