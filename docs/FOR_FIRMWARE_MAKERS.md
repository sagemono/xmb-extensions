# For makers of firmwares and plugins

How to build XMB Extensions, or only a part of it, into a custom firmware. Apps then register themselves the same way on every firmware, and users need no installer.

There are two sizes:

| | App search only | Everything |
|---|---|---|
| Adds | apps show up in your column by themselves | also the column itself, lists of choices, text input, questions, live values, Status Display, the column over a running game |
| Files you change | 1 module, 1 XML | 7 files replaced, 2 added |
| Files needed on the hard disk | none | the menus and lists in `/dev_hdd0/vsh/xmb_ext` |
| Ready for `/dev_flash` | yes, tested in RPCS3 | not yet, see [below](#everything) |

All of this is for 4.93.

## App search only
For a firmware that already has an extra column of its own.

**What it does.** Right before your column loads, it looks for `/dev_hdd0/game/*/USRDIR/xmb_ext.xml` and `/dev_hdd0/vsh/xmb_ext/apps/*.xml`. It then writes `/dev_hdd0/vsh/xmb_ext/column.xml`: your own menu, plus one entry for each app. Folders that are missing are created. App files are never copied as XML, so a broken one cannot damage your column.

**1. Point your column at the combined file.** In `explore_plugin.sprx`, the address of your column has to be:

    xmb://localhost/dev_hdd0/vsh/xmb_ext/column.xml#root

**2. Put your menu into flash** as `/dev_flash/vsh/resource/explore/xmb/category_custom.xml`. Write this line where the apps should appear:

```xml
<!--APPS-->
```

Without it they go to the end of the first `<Items>`. Keep the line within the first 24 KB of the file. The rest of the file can be longer.

```xml
<?xml version="1.0" encoding="UTF-8"?>
<XMBML version="1.0">
	<View id="root">
		<Items>
			<Query class="type:x-xmb/folder-pixmap" key="tools" src="#tools" />
			<!--APPS-->
		</Items>
	</View>
	<View id="tools">
		<Attributes>
			<Table key="cfw">
				<Pair key="icon"><String>/dev_flash/vsh/resource/explore/icon/widget.png</String></Pair>
				<Pair key="title"><String>Custom Firmware Tools</String></Pair>
			</Table>
		</Attributes>
		<Items>
			<Query class="type:x-xmb/folder-pixmap" key="cfw" attr="cfw" src="xmb://localhost/%flash/xmb/category_network.xml#seg_cfw_settings" />
		</Items>
	</View>
</XMBML>
```

In the view `root`, every line is replaced by what its target holds. So a line there names a view, and that view holds the entry you see. If you give a line in `root` its own title, the title is never shown.

**3. Add the search to your module:**

    python3 tools/add_app_search.py explore_plugin.sprx OUTFOLDER --stock SONYS_explore_plugin.sprx

`--stock` is the original `explore_plugin.sprx` of Sony's 4.93 CEX firmware. The script compares your module with it to find the two places it needs. If your module differs there, it says so and writes nothing. Your other changes stay as they are.

The module takes about 45 KB more memory, 36 KB of it a buffer. It also gets [`needs`](REGISTER_YOUR_APP.md#only-on-consoles-that-have-the-hardware), with which a line can be limited to consoles that have a certain part.

If your column should only load the apps, leave step 2 out.

## Everything
The full set replaces these files and adds two:

| File in `/dev_flash/vsh` | Package in the 4.93 D-PEX update file |
|---|---|
| `module/xmb_plugin.sprx` | dev_flash_004 |
| `resource/xai_plugin.rco` (one name corrected) | dev_flash_004 |
| `module/xmb_ingame.sprx` | dev_flash_008 |
| `module/explore_plugin.sprx` | dev_flash_009 |
| `module/kensaku_plugin.sprx` (text input) | dev_flash_009 |
| `resource/xmb_plugin_normal.rco` | dev_flash_014 |
| `resource/xmb_ingame.rco` | dev_flash_014 |

The two new files, `explore_category_custom.sprx` and `.rco`, are the column over a running game.

`python3 install.py PS3UPDAT.PUP` builds them from your update file and puts them into `out/xmb_ext`. It knows the 4.93 firmwares in the [README](../README.md#firmware) and refuses any other.

Not ready for flash yet:
- The two new files are loaded from `/dev_hdd0/vsh/xmb_ext`.
- The top level of the Network column is read from `/dev_hdd0/vsh/xmb_ext/network.xml`, and the lists of choices and settings are in that folder too. On a fresh hard disk they are missing.
- There is no switch to turn it off. These modules are the XMB. A firmware should offer a way back that works without the XMB, for example in its recovery menu.

If you want to ship the full set, please open an issue. Fixed files can then move to `/dev_flash`, so that only settings, typed texts and app files stay on the hard disk.

## Please keep the same for everyone
An app should work on every firmware without changes. These names are fixed, see [REGISTER_YOUR_APP.md](REGISTER_YOUR_APP.md#what-stays-the-same):
- `USRDIR/xmb_ext.xml` in the app's folder
- `/dev_hdd0/vsh/xmb_ext/` and its subfolder `apps/`
