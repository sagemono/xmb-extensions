# Sensor board: one temperature reading for every plugin

Reading a temperature (syscall 383) or the fan (syscall 409) blocks the calling thread until the system controller (syscon) answers. The kernel allows one such request at a time, so when several plugins do it they queue behind each other, and any that read on a thread that draws make the XMB stutter. The sensor board lets one program read and all the others look at the result without waiting.

It is an lv2 event flag with a fixed key, used as a 64 bit word:

| Bits | Content |
|---|---|
| 63..32 | bits 31..0 inverted (check) |
| 31..24 | CELL temperature in °C, 0 = unknown |
| 23..16 | RSX temperature in °C, 0 = unknown |
| 15..8 | fan speed 0..255, 0 = unknown |
| 7..0 | time stamp: time base >> 28, one step is 3.4 seconds |

- Key: `0x584D424558540001`. Attributes: priority protocol, process shared, multiple waiters, create if missing.
- Publish: clear the flag to 0, then set the whole word in one call.
- Read: ignore the word if the two halves do not match, or if the time stamp is more than 3 steps old. Then read the sensors yourself, on a thread that does not draw.
- Before you measure, look at the board. If someone else published in the last step or two, use that.

XMB Extensions publishes every 4 seconds while the corner text is on screen, from a short low priority thread. The user can set 2, 10, 30 or 60 seconds, or switch all three values off; then nothing is published. If it finds a newer reading from another program that includes the fan speed, it uses that and does not touch the sensors.

## Example (webMAN MOD style)

```c
static u32 sensor_board = 0;

static u32 sensor_stamp(void) {
	u64 tb; do { __asm__ volatile("mftb %0" : "=r"(tb)); } while(!(u32)tb);
	return (tb >> 28) & 0xFF;
}

static void publish_sensors(u8 cpu, u8 rsx, u8 fan) {
	if(!sensor_board) {
		struct { u32 protocol, pshared; u64 key; s32 flags, type; char name[8]; } attr =
			{ 2, 0x100, 0x584D424558540001ULL, 3, 0x20000, "sensors" };
		system_call_3(82, (u64)(u32)&sensor_board, (u64)(u32)&attr, 0); // sys_event_flag_create
		if(!sensor_board) return;
	}
	
	u32 v = ((u32)cpu << 24) | ((u32)rsx << 16) | ((u32)fan << 8) | sensor_stamp();
	{ system_call_2(118, sensor_board, 0); }                         // sys_event_flag_clear
	{ system_call_2(87, sensor_board, ((u64)(u32)~v << 32) | v); }   // sys_event_flag_set
}
```

In webMAN's `include/poll/fancontrol2.h` this fits right after the two `get_temperature` calls at the top, which already run every 3 seconds when dynamic fan control is on: `publish_sensors(t1, t2, old_fan);`. When the plugin stops: `system_call_1(83, sensor_board);`.

webMAN MOD has this since 1.47.50j ([issue #1456](https://github.com/aldostools/webMAN-MOD/issues/1456)). It publishes while its dynamic fan control is on, except in PS2 mode and in the first 15 seconds of a game. In the mode "Auto #2" below 60 °C the fan speed it publishes can be an old one.
