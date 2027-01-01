#!/bin/bash
# Starts a test profile in RPCS3 on a private virtual display and takes screenshots.
#
# usage: vrun.sh OUTDIR STEP...
#   N           wait until N seconds after the start
#   xmb+N       wait until N seconds after the XMB has loaded its plugins
#   key:A,B     press keys: Up Down Left Right x (cross) c (circle)
#   shot:NAME   save the picture as NAME.png
#
# environment:
#   ENVN        profile in .work/env (default: cex)
#   LIMIT       ends the run after so many seconds (default: 70)
#   NEEDMB      megabytes of memory that have to be available (default: 7000)

ROOT=$(cd "$(dirname "$0")/.." && pwd)
EMULATOR="$ROOT/.work/rpcs3/squashfs-root/AppRun"
NEEDMB=${NEEDMB:-7000}

OUT=$1
shift
STEPS="${*:-32 shot:a}"

if [ ! -x "$EMULATOR" ]; then
    echo "no emulator: in .work/rpcs3 run the RPCS3 AppImage with --appimage-extract"
    exit 1
fi
if [ "$(awk '/MemAvailable/ { print int($2 / 1024) }' /proc/meminfo)" -lt "$NEEDMB" ]; then
    echo "less than $NEEDMB MB of memory available, not started"
    exit 1
fi

PROFILE="$ROOT/.work/env/${ENVN:-cex}"
export XDG_CONFIG_HOME="$PROFILE/config"
export XDG_CACHE_HOME="$PROFILE/cache"
LOG="$XDG_CACHE_HOME/rpcs3/RPCS3.log"
mkdir -p "$OUT"
rm -f "$LOG"
# no sound
sed -i '/^Audio:/,/^[A-Z][a-z]*:$/ s/^  Renderer: .*/  Renderer: "Null"/' "$XDG_CONFIG_HOME/rpcs3/config.yml"

# What runs inside the private desktop. The emulator gets a network of its own: a second RPCS3 on the same one cannot use
# UDP port 9309 and then crashes in explore_plugin (Sony's bug)
cat > "$OUT/inner.sh" <<'INNER'
#!/bin/bash
export XMB_PRIVATE=1
QT_QPA_PLATFORM=xcb setsid unshare --user --map-current-user --net "$EMULATOR" --no-gui \
    "$PROFILE/config/rpcs3/dev_flash/vsh/module/vsh.self" > "$OUT/rpcs3.out" 2>&1 &
PID=$!
trap 'kill -KILL -- -$PID 2>/dev/null' EXIT
trap exit TERM INT HUP

START=$SECONDS
for step in $STEPS; do
    case $step in
    [0-9]*)
        while [ $((SECONDS - START)) -lt "$step" ]; do sleep 0.2; done
        ;;
    xmb+*)
        while ! grep -aq 'Loaded module: .*category_setting_plugin' "$LOG" 2>/dev/null; do sleep 0.3; done
        sleep "${step#xmb+}"
        ;;
    key:*)
        keys=${step#key:}
        python3 "$ROOT/tools/xkey.py" ${keys//,/ } 2>> "$OUT/keys.log"
        ;;
    shot:*)
        spectacle -b -n -f -o "$OUT/${step#shot:}.png" 2>/dev/null
        ;;
    esac
done
kill -TERM -- -$PID
sleep 1
kill -KILL -- -$PID 2>/dev/null
INNER
chmod +x "$OUT/inner.sh"

# Each run is a systemd unit with a memory limit, so that running out of memory ends the test and not the editor it was
# started from. Stopping the unit also ends the desktop's helpers (ksecretd, xdg-desktop-portal-kde), which outlive it
UNIT=xmbtest-$$
trap 'systemctl --user stop $UNIT.scope 2>/dev/null' EXIT
trap exit TERM INT HUP
export ROOT EMULATOR PROFILE LOG OUT STEPS
export KWIN_SCREENSHOT_NO_PERMISSION_CHECKS=1
systemd-run --user --scope --quiet --unit=$UNIT -p MemoryMax=5G -p MemorySwapMax=512M \
    timeout "${LIMIT:-70}" dbus-run-session -- \
    kwin_wayland --virtual --width 1280 --height 720 --no-lockscreen --xwayland --socket $UNIT \
    --exit-with-session "$OUT/inner.sh" > "$OUT/kwin.log" 2>&1

# faults, our modules, pictures
grep -a '^·F\|Loaded module: .*\(explore\|xmb_plugin\|category_setting\)\|load_module.*failed' "$LOG" | cut -c1-260
ls "$OUT"/*.png
