/*
 * Status Display: explore_plugin (flash.c) changes the settings file (keys.h), xmb_plugin (corner.c) reads it.
 * A second event flag tells the reader that a file changed, so that it does not have to look at the hard disk
 * all the time. It exists only while the reader runs.
 */
#define CONFIG_KEY 0x584d424558540002ul /* "XMBEXT", 2 */
