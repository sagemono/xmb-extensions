# Add your app to the extra XMB column

You need one XML file. No system file is edited, and apps cannot overwrite each other's menus.

| Your app is | Put the file here | Goes away when |
|---|---|---|
| a PKG | `/dev_hdd0/game/<TITLEID>/USRDIR/xmb_ext.xml` | the app is deleted |
| a loose tool or plugin | `/dev_hdd0/vsh/xmb_ext/apps/<name>.xml` | the file is deleted |

The list is rebuilt each time the XMB loads. After installing, restart the XMB or the console.

Start from [examples/xmb_ext.xml](../examples/xmb_ext.xml) (a menu) or [examples/settings_app](../examples/settings_app) (a menu with settings). Most apps need no plugin: the XMB shows the menu, saves what the user picks into a file, and your app reads that file.

## What stays the same
You can build on these. They will not change, and they are the same on every firmware that supports XMB Extensions:
- the name `xmb_ext.xml` and its place in your app's `USRDIR`
- the folder `/dev_hdd0/vsh/xmb_ext/`, with `apps/` for loose files
- one entry per app: the first item of the view `root`
- the fields below, the form of the files for lists of choices and typed text, and `settings.txt`

New fields may be added. Lines that read or write one firmware's own memory (`?lv1`, `?lv2`, `?cobra`) are not part of this promise.

A firmware can also have only the app search built in. Your entry, folders, links and starting apps work there. Lists of choices, text input, `confirm`, `result` and live values need the full set. Your app should therefore also work when its settings files are missing.

## Where your files go
Keep everything in your app's own folder, so that it goes away with the app:

```
/dev_hdd0/game/MYAPP0001/USRDIR/xmb_ext.xml                     the menu
/dev_hdd0/game/MYAPP0001/USRDIR/xmb_ext/select/difficulty.txt   a list of choices
/dev_hdd0/game/MYAPP0001/USRDIR/xmb_ext/input/name.txt          typed text
```

A loose tool without a folder of its own uses `/dev_hdd0/vsh/xmb_ext/select/` and `/dev_hdd0/vsh/xmb_ext/input/`. Start those file names with the tool's name, because all tools share the two folders.

## Fields of an entry

| Field | Meaning |
|---|---|
| `title`, `info`, `icon` | name, second line, path of a PNG |
| `title_rsc`, `info_rsc`, `icon_rsc` | the same by name from the firmware's own texts (`msg_...`) and icons (`tex_...`). Custom firmware has more of them than Sony's: `tex_album_icon` (a folder) and the file `/dev_flash/vsh/resource/explore/icon/widget.png` are in both. Best ship your own PNG |
| `layout` | `settings`: this entry has the icon size and title position of Sony's Settings. Not needed with the wrench. Needs `icon_rsc` |
| `icon_notation` | the theme's own 3D icon instead of `icon_rsc`, for example `WNT_XmbItemSetting`, the wrench of Sony's Settings. Needs `icon_rsc` next to it, which is used in game |
| `module_name`, `module_action` | the plugin to start, and what it gets: an address for the browser, a command for `xai_plugin` |
| `bar_action` | `none`: the columns stay visible |
| `child` = `segment` | folder that mixes apps, links and other menus |
| `str_noitem` | message in an empty folder |
| `fs_path` | file of a list of choices or of a text entry, see below (ours) |
| `confirm` | question before the entry does something (ours) |
| `ingame` = `enable` | may run over a game (ours) |
| `result` = `window` | shows the plugin's message in a window that stays, see below (ours) |

`xai_plugin` is the plugin behind the Custom Firmware Tools. It is a part of the firmware, not an app. Name it only if you want one of its commands.

## Rules
- **One entry per app.** The file needs a view with the id `root`. Only its first item appears in the column, with its own title, icon and info text; anything after it is ignored. Make it a folder and put the rest inside.
- If that first item has no table with a title, the column shows a folder named after your title ID (or file) with everything from `root` in it.
- Folder and file names may use letters, digits, `_`, `-` and `.` (64 characters at most). Others are skipped.
- Write `title` and `info` as plain text and `icon` as a full path to a PNG. There is no need to edit any .rco file.
- A folder that mixes apps, links and other menus needs `child` = `segment` and a view with only `Query` lines, as in the example. Otherwise those lines show as blank rings.
- Do not use dots in a `key`.
- Write a plain `&` in addresses, not `&amp;`.
- Give folders a `str_noitem`, or an empty one shows a loading ring forever.

## What an entry can do
- **Start an installed app** by title ID (see the example).
- **Open a web page:** `module_name` `webbrowser_plugin`, `module_action` the address.
- **Open a menu of another column:** `xmb://localhost/%flash/xmb/category_game.xml#seg_package_files`
- **Call an action of xai_plugin:** `module_name` `xai_plugin`, `module_action` for example `show_ids`. The names differ between Evilnat and HEN.

Running your own plugin (.sprx) from an entry is not possible yet.

## Live values

In the `info` text (second line) of a folder or action item, these names are replaced by current values:

| Write | Shows |
|---|---|
| `{cpu_temp}` | CELL temperature, like `62°C`, or in °F if the user chose that in Status Display |
| `{rsx_temp}` | RSX temperature |
| `{fan}` | fan speed, like `35%` |
| `{hdd_free}` | free space on the hard disk, like `213 GB` |

A value the console does not give is shown as `--`. Values are read when the XMB builds the line: for lines inside a folder, when the folder is opened. They do not tick while you look at them. Temperatures and fan come from the shared [sensor board](SENSOR_BOARD.md) when there is one from the last 70 seconds. Needs an `explore_plugin.sprx` built with `VALUES=1`.

## Symbols

Titles and info texts can hold the PS3's own symbols. Save the file as UTF-8 and put in the character itself; the form `&#xF883;` is not decoded.

| Code | Symbol | Code | Symbol |
|---|---|---|---|
| U+F880 | circle | U+F888 to F88A | L1, L2, L3 |
| U+F881 | cross | U+F88B to F88D | R1, R2, R3 |
| U+F882 | square | U+F88E, F88F | Select, Start |
| U+F883 | triangle | U+F884 to F887 | directional buttons |
| U+F896 to F89A | PS4, PS3, PS Vita, PSP, PSN logos | U+F8A0 to F8A3 | speaker: mute to loud |
| U+F8A7 to F8AB | battery levels | U+F8AC to F8AF | trophies: bronze, silver, gold, platinum |

All of them, with codes: `docs/symbols/` (made by `tools/symbols.py`).

## Text limits
- `info` may hold real line breaks (press Enter inside the text). `&#10;` is not decoded.
- Long `info` texts wrap. Keep them to two lines: more runs over the entries below.
- Keep `title` on one line. A title that is too long scrolls while selected.

## An entry with a list of choices
X or triangle opens the same side menu that Settings uses. Needs the build with selector support.

```xml
<Table key="speed">
	<Pair key="title"><String>Speed</String></Pair>
	<Pair key="icon"><String>/dev_hdd0/game/MYAPP0001/USRDIR/icon.png</String></Pair>
	<Pair key="fs_path"><String>/dev_hdd0/game/MYAPP0001/USRDIR/xmb_ext/select/speed.txt</String></Pair>
</Table>
...
<Item class="type:x-xmb/xmliboard" key="speed" attr="speed" />
```

`speed.txt` (UTF-8, under 3 KB, at most 40 choices):

```
01
Slow
Normal
Fast
```

- The first line is the current choice, always two digits, counted from 00. A pick is written back there. The choice stands to the right of the title, where Sony's Settings show theirs, and your description (`info`) stays as it is. Your app reads the same file.
- An on/off setting of your own app is a list with the choices `msg_off` and `msg_on`.
- To look like Sony's Settings, give the entry the wrench: `icon_rsc` = `tex_sett` and `icon_notation` = `WNT_XmbItemSetting`. The page then gets the sizes and distances of a Settings page. Entries with another `icon_rsc` on the same page need `layout` = `settings` to line up with it. Do not mix them with folders or with picture files (`icon`), which keep the XMB's larger size.
- The file has to exist: put it into your PKG. Installing the PKG again may bring back the file from the PKG, and with it the default. If that matters, leave the file out and let your app write it when it is missing.
- To run a command instead of saving: start the file with `-0` (`-` and the choice the menu starts on), write each line as `text|action`, and add a `module_name` pair to the table. The plugin gets `action` as it would from `module_action`. An action is at most 62 characters long.

Reading the choice in your app:

```c
int read_choice(const char *path, int fallback)
{
	char c[2];
	FILE *f = fopen(path, "rb");
	if (!f) return fallback;
	int ok = fread(c, 1, 2, f) == 2 && c[0] >= '0' && c[0] <= '9' && c[1] >= '0' && c[1] <= '9';
	fclose(f);
	return ok ? (c[0] - '0') * 10 + c[1] - '0' : fallback;
}

int speed = read_choice("/dev_hdd0/game/MYAPP0001/USRDIR/xmb_ext/select/speed.txt", 1);
```

## An on/off entry that shows the current state
Same entry as above, but the first line of the file says where to read the state. The XMB keeps your description (`info` or `info_rsc`), shows the state to the right of the title, and reads it again every time. Keep titles of such entries short: on a 4:3 screen a very long title is cut to make room for the state.

```
?/dev_hdd0/game/MYAPP0001/USRDIR/turbo.on
Off|turbo_off
On|turbo_on
```

- `?/path`: the first choice is current while that file or folder does not exist, the second one while it does.
- `?cobra:N`: byte N (0 to 23) of Cobra's settings is the number of the current choice. The numbers belong to Evilnat's Cobra 8.5.
- `?cobra:N=A,B,C...`: for a list with more than two choices. The first choice is current while byte N is A, the second one while it is B, and so on. Decimal numbers, one for each line.
- `?reg:N=A,B,C...`: the same for number N (hex) of the console's system settings. The console's region is `?reg:1d=0,131,132,...`.
- `?key:NAME=A,B,C...`: a line of the settings file (below). The first choice is current while the value is A, and so on. Picking a choice saves it; no action is needed.
- `?plu:NAME`: On while Cobra has a plugin of this name loaded into the XMB.
- `?set:ID:METHOD:VALUE0:VALUE1` or `...:VALUE1:NUMBER`: a console setting, read through a function of vsh's `xsetting` library (ID = its number there, METHOD = offset in its table, NUMBER = number of the setting). DLNA is `?set:d0261d72:14:0:1:72`.
- `?eep:ADDRESS:VALUE0:VALUE1`: a byte of the system controller's memory. Slow to read, so the value is kept for 30 seconds.
- `?lv1:ADDRESS:VALUE0:VALUE1`, `?lv2:...`: a word of the hypervisor's or the kernel's code. `?lv1p:WORD:WORD:OFFSET:VALUE0:VALUE1:FIRST:LAST[:FIRST:LAST]` is for hypervisor modules, whose pages can be anywhere: it looks for the two words at one place of each page from FIRST to LAST and reads the word OFFSET bytes further. **Take addresses from the firmware file you support. Never search for them on a running console.** Lines like these work for one firmware version only.
- Numbers are hex, except those after `cobra:` and after `=`. The first choice is current while the value is VALUE0, the second one while it is VALUE1; any other value counts as unknown.
- An action `cobra:N=V` needs no plugin: it writes V to byte N (17 to 22) of Cobra's settings.
- `?!` instead of `?` swaps the two states.
- Except with `?key:`, each line needs an action, and the table needs `module_name`. The action does the work; the XMB only reads the state. Picking the current choice does nothing, so an action that only flips the state is safe here: use the same one on both lines. In a list with `=` every pick runs its action, also the current one.
- If the state cannot be read, only the description is shown and any pick runs its action.
- A line reads its state again every time it gets the highlight, so a state changed by another line or by Settings is picked up. Right after a pick the new state is shown before the action has finished; if the action fails, the line is right again the next time the highlight comes to it (after 3 seconds).
- `msg_off` and `msg_on` are the firmware's own words for Off and On, in the user's language.

## The settings file
`/dev_hdd0/vsh/xmb_ext/settings.txt` holds the settings of the column itself, and yours if you like. It is plain text:

```
# a comment
unit=C
MYAPP0001.speed=2
```

- One `name=value` a line. The value is everything after the first `=`, up to the end of the line. No quotes, no sections, no types. UTF-8.
- Start your names with your app's ID and a dot. A name has at most 46 characters. Values picked with `?key:` have at most 63 bytes, typed ones 511.
- Saving changes only that line. All others stay as they are, also comments and names nobody knows.
- A missing name is normal: use your default. A list shows no value until the user picks one.
- A list of choices: first line `?key:MYAPP0001.speed=1,2,3`, then one line of text for each value. A text entry: `fs_path` = `/dev_hdd0/vsh/xmb_ext/input/=MYAPP0001.name`.
- Files in your own folder still work. They have one advantage: they go away with your app, lines in the settings file stay.

Reading it in your app:

```c
/* 1 and the value in out, or 0 if it is not there */
int read_setting(const char *name, char *out, int max)
{
	char line[600];
	size_t n = strlen(name);
	int found = 0;
	FILE *f = fopen("/dev_hdd0/vsh/xmb_ext/settings.txt", "r");

	if (!f) return 0;
	while (!found && fgets(line, sizeof line, f))
		if (!strncmp(line, name, n) && line[n] == '=') {
			line[strcspn(line, "\r\n")] = 0;
			snprintf(out, max, "%s", line + n + 1);
			found = 1;
		}
	fclose(f);
	return found;
}
```

### The banner and the corner
`banner` is the line under the clock, `corner` the text at the bottom right (D-PEX only). Status Display changes both, and they can be edited by hand:

```
banner=CPU: %cpu  RSX: %rsx  Hi
corner=IP Address: %ip\nFan: %fan
```

- Fields: `%cpu %rsx %fan %hdd %up %ip %host %from`. Each gives only the value. `%cpu%` works too, for a value with a letter right behind it.
- `\n` starts a new line in the corner. `\uF881` is a character by its number, for the symbols above.
- A banner text that does not fit scrolls.
- These two belong to the user. Do not change them from your app.

## Only on consoles that have the hardware
Not every PS3 has Wi-Fi, card slots or Control for HDMI. Add `needs` to the line itself (not to its table), and the line only exists on consoles that have it:

```xml
<Item class="type:x-xmb/module-action" key="cec" attr="cec" needs="hdmi_control" />
```

| Word | The console has |
|---|---|
| `hdmi` | an HDMI output |
| `hdmi_control` | Control for HDMI (HDMI-CEC) |
| `wifi` | Wi-Fi |
| `ms`, `sd`, `cf` | slots for Memory Stick, SD card, CompactFlash (a console has all three or none) |
| `nor`, `nand` | NOR or NAND flash memory |
| `fat`, `slim`, `superslim` | this generation: CECHA to CECHQ, CECH-20xx to 30xx, CECH-40xx to 43xx |
| `japan`, `usa`, `europe`, `korea`, `uk`, `mexico`, `australia`, `southasia`, `taiwan`, `russia`, `china`, `hongkong`, `brazil` | the product code of this region |
| `cex` | the product code of a retail console, any region |
| `dex`, `tool`, `arcade` | the product code of a debugging station, a reference tool, an arcade system |

- Several words with spaces between them: all of them are needed, `needs="hdmi wifi"`.
- Words with `|` between them, without spaces: one of them is enough, `needs="usa|mexico"`. Both together: `needs="uk|europe hdmi"`.
- The region is where the console was made for, not its language. `uk` and `europe` are two different regions.
- `cex` and `dex` are about the console's product code, not its firmware. A retail console that was converted to DEX counts as `dex` and has no region.
- It works on `<Item>` and `<Query>`, in every menu file and also while a game is running.
- All words of an entry and the folders it is in may have 127 characters together.
- On the first line of your file, which is the entry in the column, it hides the whole app.
- Write the words exactly as above. An unknown word counts as missing.
- Ask for the part you need, not for the generation: two consoles of the same generation can differ, for example in Wi-Fi and card slots.
- HDMI, Wi-Fi and card slots are the answers Sony's own System Settings use. They are about the console itself: a card reader on a USB port does not count as a slot.
- If the console gives no answer, the line is shown.

## Ask before doing something
Add `confirm` to an entry that runs an action or has a list of choices. Pressing X (or picking a different value) first opens Sony's own Yes/No screen with your text, starting on No. Only Yes goes on. With exactly two choices there is no list: X asks at once and Yes switches to the other one. Short lines are centred for you; if a line is too long for the screen, the whole text is set as normal paragraphs instead.

```xml
<Pair key="confirm"><String>All saved levels will be deleted. Are you sure?</String></Pair>
```

- The text can also be the name of a firmware text (`msg_...`). At most 511 characters.
- Please use this instead of a folder that holds only one "are you sure" entry.
- In a game, Sony's question about quitting the game comes after yours.

## Show a result in a window
Plugins such as `xai_plugin` answer with a notification that fades after a few seconds. With `result` = `window` on a `module-action` entry, the text opens in the window that Sony uses for "About This Game" instead, and stays until the user presses O.

```xml
<Pair key="module_name"><String>xai_plugin</String></Pair>
<Pair key="module_action"><String>show_ids</String></Pair>
<Pair key="bar_action"><String>none</String></Pair>
<Pair key="result"><String>window</String></Pair>
```

- Only for entries that tell something and are done in a moment. The XMB waits up to 3 seconds for the text; if none comes, the notification appears as usual.
- Only the first message of an action goes into the window, at most 511 characters.
- It works for `xai_plugin` of Evilnat 4.93. Other plugins keep their notifications.

## An entry for typing text
X opens Sony's on-screen keyboard. Needs the build with text entry support (`kensaku_plugin.sprx` is one of its files).

```xml
<Table key="nick">
	<Pair key="title"><String>Nickname</String></Pair>
	<Pair key="info"><String>Not set</String></Pair>
	<Pair key="icon"><String>/dev_hdd0/game/MYAPP0001/USRDIR/icon.png</String></Pair>
	<Pair key="module_name"><String>kensaku_plugin</String></Pair>
	<Pair key="bar_action"><String>none</String></Pair>
	<Pair key="fs_path"><String>/dev_hdd0/game/MYAPP0001/USRDIR/xmb_ext/input/nick.txt</String></Pair>
</Table>
...
<Item class="type:x-xmb/xmliboard" key="nick" attr="nick" />
```

- The file holds only the text: one line of UTF-8, at most 511 characters. Your app reads the same file. It does not have to exist, but its folder does.
- The keyboard shows `title` as its heading and starts with the current text. Enter saves; cancel changes nothing.
- The text is the second line of the entry. While it is empty, `info` is shown there.
- The text is saved as plain, readable text. Do not ask for passwords this way.

## While a game is running
The column is also in the XMB that opens over a game with the PS button. It reads the same files, with these differences:

- Folders, titles, second lines and live values work the same.
- Starting an app or a tool first asks to quit the game. That is Sony's own message.
- A line, a list of choices or a text entry that uses `xai_plugin` or `kensaku_plugin` can run without quitting: add `<Pair key="ingame"><String>enable</String></Pair>` to its table. Other plugins always ask first. Only use it for things that are safe while a game runs, never for writing to flash, restarting or long copies.
- A `module-action` line without `module_name` only shows its text; X does nothing.
- Keep each XML file small. A file of 180 KB shows nothing in game; files up to 22 KB are tested.
- Known problem: entries with a list of choices or typed text show a loading ring in game instead of their own PNG. They work all the same, and folders show their PNG.
- Use picture files (`icon`) and plain text (`title`, `info`). Firmware names (`icon_rsc`, `title_rsc`, `info_rsc`) only work in game if they were copied when XMB Extensions was built; a missing one can make the whole entry invisible.
- Only these line types are known in game: `folder-pixmap`, `module-action`, `xmliboard`, installed games, and those of Sony's Network column.
