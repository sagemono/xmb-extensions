"""Presses keys in the X display given by DISPLAY (XTEST). For tools/vrun.sh.

usage: xkey.py Up Down x ...
"""
import ctypes
import sys
import time

HOLD = 0.12  # seconds
PAUSE = 0.3


def main():
    x11 = ctypes.CDLL('libX11.so.6')
    xtest = ctypes.CDLL('libXtst.so.6')
    x11.XOpenDisplay.restype = ctypes.c_void_p
    x11.XStringToKeysym.restype = ctypes.c_ulong
    x11.XKeysymToKeycode.argtypes = [ctypes.c_void_p, ctypes.c_ulong]
    x11.XFlush.argtypes = [ctypes.c_void_p]
    xtest.XTestFakeKeyEvent.argtypes = [ctypes.c_void_p, ctypes.c_uint, ctypes.c_int, ctypes.c_ulong]

    display = x11.XOpenDisplay(None)
    if not display:
        sys.exit('no display')

    def send(code, down):
        xtest.XTestFakeKeyEvent(display, code, down, 0)
        x11.XFlush(display)

    for key in sys.argv[1:]:
        code = x11.XKeysymToKeycode(display, x11.XStringToKeysym(key.encode()))
        if not code:
            sys.exit('unknown key ' + key)
        send(code, True)
        time.sleep(HOLD)
        send(code, False)
        time.sleep(PAUSE)


if __name__ == '__main__':
    main()
