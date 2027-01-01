# XMB Extensions

> QoL features and extensions for the XrossMediaBar, aimed at emulating Sony's design language for homebrew developers

Adds a new column, "Homebrew", to the PS3's XMB. Apps and tools can register their own menu in it, and the menus look and behave like Sony's.

![The Homebrew column on the XMB](assets/extensions.webp)

**Beta** 

It runs on one real console so far: 4.93 D-PEX (Evilnat). The other firmwares below were only tested in the RPCS3 emulator, or only built.

## What you get
- An 11th column. No existing column is replaced.
- One entry for each app that registers itself with a single XML file: see [docs/REGISTER_YOUR_APP.md](docs/REGISTER_YOUR_APP.md) and [examples/](examples/).
- Menus can have lists of choices, text input and live values, drawn by Sony's own code.
- Temperatures, fan speed, free space and more in the clock banner or in the lower right corner (Status Display).
- The charge of the controller next to the clock.
- The column is also there in the XMB that opens over a running game.
- On Evilnat's firmware: the Custom Firmware Tools move into the column, with lists of choices that show the current value instead of nested folders.

## Firmware
| 4.93 | State |
|---|---|
| D-PEX (Evilnat) | used on a real console |
| CEX (Evilnat) | tested in RPCS3 |
| PEX (Evilnat) | builds, not run |
| Sony's files (HFW with HEN) | tested in RPCS3. Not known whether HEN loads the patched files, or whether HFW changes the files that are patched |

Any other version is refused before anything is built or copied.

Do you develop firmware? [docs/FOR_FIRMWARE_MAKERS.md](docs/FOR_FIRMWARE_MAKERS.md) tells how to build in the app search, or all of it.

## What you need
On the PS3: one of the firmwares above and [webMAN MOD](https://github.com/aldostools/webMAN-MOD), with its FTP and web server on.

On the computer:
- Python 3.10 or newer and Pillow 11.2 or newer (`pip install -U Pillow`)
- scetool with a `data/keys` file that has the 4.93 keys. If it is not found, set `SCETOOL` to the program and `SCETOOL_DIR` to the folder that contains `data`.

No compiler is needed, unless you change the C code in `src/`.

## Installing and quick prototyping
Switch the PS3 on, stay in the XMB, and run this with the address of your PS3:

    python3 install.py 192.168.1.20

It reads the firmware files it needs from your console, patches them on your computer, copies the result to `/dev_hdd0/vsh/xmb_ext` and reloads the XMB. To see what it builds without changing the console, add `--build-only`.

You can also build from a firmware file and copy it over later:

    python3 install.py PS3UPDAT.PUP
    python3 tools/deploy.py --host 192.168.1.20

## After a restart
`/dev_flash` is never written to. webMAN only shows the patched files to the XMB in place of the originals, and forgets that when the PS3 restarts. So:
- **To load it again**, run `python3 tools/deploy.py --remap`.
- **If something goes wrong**, restart the PS3 and the normal XMB is back.

## Remove
With the PS3 on and in the XMB:

    python3 tools/deploy.py --remove

It takes back the remaps and deletes what it copied to `/dev_hdd0/vsh/xmb_ext`. Restart the PS3 when it is done. It lists your settings, texts and app files first and asks whether to delete them as well. With `--remove --check` it only shows that list.

Without a computer: restart the PS3, then delete the folder `/dev_hdd0/vsh/xmb_ext` with a file manager.

## Settings
Use **Homebrew > Status Display** on the PS3, or edit `/dev_hdd0/vsh/xmb_ext/settings.txt`, which explains itself. An update adds new settings to that file and leaves your own lines alone.

The entries of the column are in `/dev_hdd0/vsh/xmb_ext/category_custom.xml`.

## Information Board
Sony's old news ticker can be shown again. Its files are not included: you need a folder with `rss.swf` and the folder `string` from the Information Board of firmware 2.80, an `icon.png`, and `data/country-select.xml`, which names the addresses of the news and the background. Add `--infoboard FOLDER` to the install command.

## Known problems
When you report a problem, please add the version: **Homebrew > System Status > XMB Extensions**.
- "Show Information" in the CEX2DEX tools hung the console's file system once, and only a restart helped. The cause is not known.
- In game, entries with a list of choices show a loading ring instead of their own PNG icon. They still work.
- With the corner text switched on, it covers the "Options" hint on some pages.

## For developers
Working with a coding agent? [AGENTS.md](AGENTS.md) has what it needs to register an app or to change this project.

`install.py` and the scripts in `tools/` are the build. `src/` is the code that is added to Sony's modules; `blobs/` is the same code already compiled. After a change in `src/`, run `python3 tools/scancode.py` (needs the PS3 toolchain). `maps/` tells where things are in each firmware's modules.

What is where in `tools/`:

| File | What it does |
|---|---|
| `build_cfw.py`, `build_ingame.py` | build the files for the normal XMB and for the one over a game; `install.py` calls them |
| `patch_xmb.py` | `xmb_plugin`: the column in the row, clock, banner and corner |
| `patch_explore.py` | `explore_plugin`: the column's menu, app search, live values |
| `patch_lines.py` | what entries can do: lists, text entries, questions, windows, Information Board |
| `patch_ingame.py`, `patch_keyboard.py` | `xmb_ingame`, and the keyboard of `kensaku_plugin` |
| `patch_common.py`, `prxedit.py`, `prx.py` | changing a module: code, data, relocations |
| `port.py`, `make_maps.py` | find the same places in another firmware |
| `rco.py`, `rco_*.py` | layouts: add columns, pictures and texts |
| `slim_menu.py` | makes the menu of the Custom Firmware Tools |
| `deploy.py`, `ps3ftp.py` | copy to the PS3, load, remove |
| `scancode.py`, `sce.py`, `cfw_extract.py` | compile `src/`, sign modules, read firmware files |
| `symbols.py`, `emoji.py` | pictures of the PS3's private characters |
| `make_env.py`, `vrun.sh`, `xkey.py` | tests in RPCS3 |

What is where in `src/`:

| File | What it does |
|---|---|
| `scan.c` | finds the apps and writes the column's menu |
| `flash.c` | what happens when an entry is pressed: questions, plugins, result windows |
| `flash_list.h` | lists of choices and text entries |
| `flash_state.h` | reads what is set now, for the second line of an entry |
| `flash_board.h` | the Information Board window |
| `corner.c` | the text in the corner, the banner next to the clock, clock position and battery |
| `values.c` | live values such as `{cpu_temp}` in descriptions |
| `needs.c` | hides entries the console has no hardware for |
| `kensaku_stub.S` | lets text entries use the keyboard of Sony's Internet Search |
| `fade2_stub.S` | hides the second line of an entry while it is not selected |
| `bigobj_stub.S` | makes room for the column's position in the in-game XMB |
| `lv2.h`, `config.h`, `keys.h`, `sensors.h` | shared: system calls, settings file, sensors |

Each `NAME_stub.S` holds the places where Sony's code jumps to ours. Three of them need no C; their C files are empty. The code runs inside Sony's modules, so it has no C library and no data segment.

This repository contains no files from Sony or from any custom firmware.

## AI

Crunched through with Opus 5.6

## License
GNU General Public License, version 3: see [LICENSE](LICENSE).
