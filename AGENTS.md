# For coding agents

XMB Extensions adds a column to the PS3's XMB (firmware 4.93) in which homebrew registers its own menu. Find your task:

| Task | Read |
|---|---|
| Add an app, tool or plugin to the column | [Register an app](#register-an-app), then [docs/REGISTER_YOUR_APP.md](docs/REGISTER_YOUR_APP.md), the full reference |
| Change XMB Extensions itself | [Contribute](#contribute), then "For developers" in [README.md](README.md#for-developers) |
| Build it into a firmware | [docs/FOR_FIRMWARE_MAKERS.md](docs/FOR_FIRMWARE_MAKERS.md) |
| Read temperatures and fan speed in another plugin | [docs/SENSOR_BOARD.md](docs/SENSOR_BOARD.md) |

These menus are Sony's own format with a few additions. Do not guess fields, classes or icon names: use what is in the reference and the examples, and say so if something is not there.

## Safety
The console is somebody's real hardware, and a mistake in these modules can leave it without a working XMB.

- **Ask before you first change a console:** `install.py ADDRESS`, `deploy.py`, uploads, reloading the XMB. Once the user agreed to try out a menu on it, upload and reload as often as that needs. `install.py ADDRESS --build-only` and `deploy.py --check` only read from it.
- **Never write to `/dev_flash`.** Everything belongs in `/dev_hdd0/vsh/xmb_ext` or in the app's own folder. A restart then always brings back the normal XMB.
- **Never make it load at power-on** (`boot_init.txt` and the like). That has hung a console before the XMB came up, and only Safe Mode got it out.
- **Never search LV1 or LV2 memory on a running console.** It has crashed one. Find addresses offline in the firmware's files.
- **Never commit files from Sony or a custom firmware,** or anything made from them: modules, layouts, icons, fonts, keys, firmware files. `.gitignore` covers the usual ones.
- Keep IDPS, PSID and MAC addresses out of logs, issues and commits.

## Register an app
One XML file, no compiler, no changes to this repository.

| The app is | File |
|---|---|
| a PKG | `/dev_hdd0/game/<TITLEID>/USRDIR/xmb_ext.xml` |
| a loose tool or plugin | `/dev_hdd0/vsh/xmb_ext/apps/<name>.xml` |

1. Copy [examples/xmb_ext.xml](examples/xmb_ext.xml) (a menu) or [examples/settings_app](examples/settings_app) (a menu with settings).
2. Replace `MYAPP0001` with the title ID everywhere, also in the paths.
3. Put the files of lists (`xmb_ext/select/*.txt`) and the folder for typed texts (`xmb_ext/input/`) into the PKG, next to `xmb_ext.xml`. The XMB does not create them.
4. In the app, read the files that the menu saves. C code for it is in the reference, under "An entry with a list of choices" and "The settings file". Use a default when a file or a name is missing.

### What goes wrong most often
- **A plain `&` in addresses, never `&amp;`.** The files are therefore not valid XML. Do not run them through a formatter or an XML library that writes them back.
- **One entry per app:** only the first item of the view `root` is shown. Put everything else into the folder it opens.
- `root`, and the view it links to, have to be in the first 24 KB of the file.
- A folder with `child` = `segment` opens a view with only `<Query>` lines. `<Item>` lines go into a view of their own, which a `<Query>` links to.
- Write `<String>` without attributes, and close every tag and quote.
- No dots in a `key`. File and folder names: letters, digits, `_`, `-`, `.`, at most 64 characters.
- `&#xF883;` and `&#10;` are not decoded. Save as UTF-8 and use the character itself.
- Every folder needs a `str_noitem`, or an empty one shows a loading ring forever.
- The first line of a list file is the current choice: two digits, counted from `00`.
- Settings in `settings.txt` start with the app's ID: `MYAPP0001.speed=2`. `banner` and `corner` belong to the user.
- An entry cannot start your own `.sprx`.
- `?lv1`, `?lv2` and `?cobra` lines work on one firmware version only. Avoid them in an app for everyone.

### Keep to Sony's design
- No folders inside folders for a few options. Use a list of choices, also for on and off (`msg_off`, `msg_on`).
- `info` says what the setting does, in one short line. The XMB shows the current value by itself.
- `confirm` for anything that deletes or cannot be undone, instead of a folder with "are you sure" in it.
- `needs` for entries that only make sense on some consoles, for example `needs="wifi"`.
- `ingame` = `enable` only for what is safe while a game runs.

### Check it
This finds tags that are not closed. It reads the file with `&` replaced and writes nothing:

    python3 -c "import sys, xml.dom.minidom as m; [m.parseString(open(f, 'rb').read().replace(b'&', b'&amp;')) for f in sys.argv[1:]]; print('ok')" xmb_ext.xml

Then check by reading: every `src="#name"` has a `<View id="name">`, every `attr` has a `<Table key>` in the same view, and every path exists in the PKG.

### Try it on a console
Only a console shows whether it really works, and trying is quick: change the file, run one command, and the XMB is back with the change in about 10 seconds. No PKG and no restart are needed.

[webMAN MOD](https://github.com/aldostools/webMAN-MOD) has to run on the PS3, with its FTP and web server on: the scripts use it for the upload, the remaps and the reload. The PS3 has to show the XMB, not a game.

1. Once: `python3 install.py ADDRESS` installs XMB Extensions and leaves the built files in `out/`.
2. Copy the menu to `out/xmb_ext/apps/myapp.xml`. While trying, keep lists in `out/xmb_ext/select/` and point `fs_path` to `/dev_hdd0/vsh/xmb_ext/select/NAME.txt`, or `/dev_hdd0/vsh/xmb_ext/input/NAME.txt` for typed text.
3. `python3 tools/deploy.py --host ADDRESS` uploads what changed and reloads the XMB. It remembers the address, so later `python3 tools/deploy.py` is enough.
4. The user looks at the screen and tells you what they see. Change the file and go back to step 3.

- `deploy.py --check` shows what would be uploaded.
- After a restart of the PS3, `deploy.py --remap` loads XMB Extensions again.
- Keep your own copy of the menu outside `out/`, which `install.py` builds again.
- `deploy.py` deletes nothing on the console and keeps choices made there. When you are done, delete the test files by FTP.
- For the PKG, change the paths back to the app's own folder. Files in `/dev_hdd0/game/` are not uploaded by `deploy.py`; use any FTP client, then `deploy.py --remap` to reload.

To see what the XMB made of the file, read `/dev_hdd0/vsh/xmb_ext/column.xml` by FTP. It is written again each time the XMB loads.

| What you see | Reason |
|---|---|
| no `ext_<TITLEID>` or `ext_<name>_xml` in it | the file is in the wrong place, or its name has other characters |
| a folder named after the title ID or file | the first item of `root` has no table that could be read |
| blank rings instead of lines | `<Item>` lines in a view that is opened with `child` = `segment` |
| a ring that never stops | an empty folder without `str_noitem` |
| the whole app is missing, but `column.xml` has it | a `needs` word the console does not have, or a misspelled one |

Say clearly what you could not test.

## Contribute
`install.py` reads the modules from the user's own firmware, the `tools/patch_*.py` scripts change them, and the code from `src/` is added. What each file does is listed in [README.md](README.md#for-developers).

**Code in `src/`** runs inside Sony's modules:
- No imports, no C library, no global variables, no string literals, no floating point. Texts and buffers come in through pointers from `NAME_stub.S`.
- After any change there, also of a comment, run `python3 tools/scancode.py` and commit `blobs/` with it. It needs `powerpc64-linux-gnu-gcc`. Never edit `blobs/` by hand.
- Structures in C and their texts in `NAME_stub.S` have the same order and sizes. Change both.
- Most of it runs on the threads that draw the XMB. Do not wait or read sensors there; that belongs in the worker thread of `corner.c`.

**Scripts in `tools/`:**
- Addresses are those of Sony's 4.93 CEX modules, loaded at `0x01000000`. `module.at(address)` finds the same place in other firmwares.
- A new address needs new `maps/` (`tools/make_maps.py`, which needs decrypted CEX modules that are not in this repository). Without them, say in the pull request that the maps are missing.
- Each change names the instruction it expects to find. If that check fails, the address is wrong: do not remove the check.

**What has to stay the same:** apps depend on everything under [What stays the same](docs/REGISTER_YOUR_APP.md#what-stays-the-same). Add fields, do not rename or change them. A new field also goes into that document.

**No overlays and no widgets of our own.** Use what Sony's modules already draw and do.

**Before a pull request:**
1. `python3 install.py PS3UPDAT.PUP` has to build, best with both a CEX and a D-PEX 4.93 firmware file. It changes nothing on a console.
2. Changed menus pass the check above.
3. Write down what was tested and where: real console, RPCS3 or only built. There are no automatic tests. `tools/vrun.sh` runs the XMB in RPCS3, but needs a test profile you have to set up yourself.
4. Keep the change small, in the style of the code around it: plain names, and comments that say why.
