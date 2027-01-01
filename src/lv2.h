/* Types and system call numbers of the PS3's kernel (lv2), for all files here. */
#ifndef LV2_H
#define LV2_H

typedef unsigned long u64;
typedef unsigned int u32;
typedef unsigned short u16;
typedef unsigned char u8;

enum {
	SYS_LV2_PEEK = 6,            /* custom firmware only */
	SYS_COBRA = 8,               /* Cobra's commands; for addresses a peek into the hypervisor */
	SYS_THREAD_EXIT = 41,
	SYS_THREAD_JOIN = 44,
	SYS_THREAD_CREATE = 52,
	SYS_THREAD_START = 53,
	SYS_EVENT_FLAG_CREATE = 82,
	SYS_EVENT_FLAG_DESTROY = 83,
	SYS_EVENT_FLAG_SET = 87,
	SYS_EVENT_FLAG_CLEAR = 118,
	SYS_EVENT_FLAG_GET = 139,
	SYS_USLEEP = 141,
	SYS_TIMEBASE_FREQUENCY = 147,
	SYS_GET_TEMPERATURE = 383,   /* asks the system controller: slow */
	SYS_GET_PLATFORM_ID = 387,
	SYS_TTY_WRITE = 403,
	SYS_GET_FAN = 409,           /* asks the system controller: slow */
	SYS_NET_INFO = 722,
	SYS_FS_OPEN = 801,
	SYS_FS_READ = 802,
	SYS_FS_WRITE = 803,
	SYS_FS_CLOSE = 804,
	SYS_FS_OPENDIR = 805,
	SYS_FS_READDIR = 806,
	SYS_FS_CLOSEDIR = 807,
	SYS_FS_STAT = 808,
	SYS_FS_MKDIR = 811,
	SYS_FS_RENAME = 812,
	SYS_FS_UNLINK = 814,
	SYS_FS_LSEEK = 818,
	SYS_FS_FREE_SPACE = 840,
	SYS_UPDATE_MANAGER = 863,    /* request 0x600b: a byte of the system controller's memory */
	SYS_APPLIANCE_INFO = 867,    /* request 0x19004: the product code */
	SYS_FLASH_INFO = 874,        /* NOR or NAND */
};

/* flags of SYS_FS_OPEN */
#define O_READ 0
#define O_READ_WRITE 2
#define O_WRITE_NEW 01101            /* write only, create, truncate */

/* ticks of the time base register in a second */
#define SECOND 79800000ul

/* four letters as a number, to compare texts without string literals */
#define FOUR(a, b, c, d) ((u32)(a) << 24 | (u32)(b) << 16 | (u32)(c) << 8 | (u32)(d))

#endif
