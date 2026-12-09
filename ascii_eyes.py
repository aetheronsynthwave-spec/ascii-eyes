"""
ASCII Eyes - a live ASCII-art desktop wallpaper for Windows.

A full-screen close-up of an eye drawn entirely in ASCII characters, rendered
*behind your desktop icons* like Lively Wallpaper. By default it is a GPU
(OpenGL shader) "hunter eye": a narrow almond with sharp corners and a positive
canthal tilt under a low, heavy brow, in black and white with a dark vignette,
running at the monitor's refresh rate. It follows the cursor and blinks. Grab
either lid anywhere along it, or a corner, and drag to reshape the eye (narrower hunter
eyes, rounder doe eyes, more or less tilt); the shape is saved and kept across
restarts. Right-click the desktop to reset it. The + button in the top-left
corner (or running the exe again) opens a settings window: theme, colours,
pupil, black and white, eye size, vignette, follow speed, frame rate. Without a usable GPU it falls back to a numpy/GDI renderer.

Themes (Ctrl + Alt + Shift + T cycles; the choice is remembered)
    noir      black and white (default)
    amethyst, crimson, azure, tawny, prism   colour variants of the shader eye
    CPU fallback themes: azure, carmine, tawny, prism, crimson (the crimson
    3D eyeball is adapted from github.com/Deathmetal-1/crimson-ascii-eye, MIT)

Usage
    pythonw ascii_eyes.py                  run as wallpaper (no console window)
    pythonw ascii_eyes.py --theme carmine  start with a given theme
    python  ascii_eyes.py --preview        run in a normal window for testing
    python  ascii_eyes.py --settings       open the settings window
    python  ascii_eyes.py --stop           stop the running wallpaper
    python  ascii_eyes.py --install-startup / --remove-startup

Quit hotkey while running: Ctrl + Alt + Shift + Q

Needs: Python 3.8+, numpy  (pip install numpy)
"""

import argparse
import json
import ctypes
import ctypes.wintypes as wt
import math
import os
import random
import re
import subprocess
import sys
import time

import numpy as np

# ---------------------------------------------------------------- settings --
FONT_FAMILY = "Consolas"
FONT_SIZE = 9            # smaller = more detail (and more CPU)
FPS = 30
EYE_SCALE = 1.0          # overall size of the eyes
SLEEP_AFTER = 45.0       # seconds of mouse idleness before the eyes get sleepy
MOTES = 70               # drifting background sparkles (0 = off)
CURSOR_TRAIL = True      # glitter trail behind the mouse on the desktop
REACT_TO_CLICKS = True   # flinch / wink / look curious when you click the desktop
SMILE_HOVER = 1.0        # seconds the cursor rests between the eyes before she smiles

THEME = "azure"          # starting theme: azure, carmine, tawny, prism, crimson
                         # (Ctrl+Alt+Shift+T cycles; your last choice is remembered)
CURSOR_LIGHT = True      # the cursor is a soft light that brightens the skin and
                         # moves the reflections in the eyes
TEARS = True             # tears well up and roll down (poke an eye to make her cry)
USE_GPU = True           # draw the big 3D eye on the graphics card (fast); False = old CPU look

# Each theme gives every feature the same number of colour tones (dark -> light).
# Characters are drawn light-on-dark, so "dark" tones read as shadow.
THEMES = {
    # icy blue, the original look
    "azure": {
        "background": "#060508", "iris_style": "fibers",
        "skin":    ["#38241f", "#5a3c33", "#80574a", "#a87563"],
        "blush":   ["#7a3a4c", "#a8546a"],
        "shadow":  ["#5e2d4f", "#8f4879", "#c46aa0"],
        "glitter": ["#ffd9f2"],
        "sclera":  ["#7e8090", "#adb0be", "#dcdee8"],
        "tear":    ["#c97585"],
        "iris":    ["#2a4b80", "#4777b8", "#73a3dc", "#abd0f6", "#e8f4ff"],
        "shine":   ["#ffffff"],
        "lash":    ["#a8909e", "#f6e9f1"],
        "liner":   ["#b8487f", "#ff86bd"],
        "brow":    ["#5e4047", "#8a6169", "#b88b94"],
        "crease":  ["#5e424a"],
        "spark":   ["#3e3350", "#8b6fb0", "#f3dcff"],
        "tearfx":  ["#4f7fb8", "#d6ecff"],
    },
    # gothic crimson: pale skin, smoky black lids, thorned blood-red iris,
    # slit pupil, embers instead of sparkles, and tears of blood
    "carmine": {
        "background": "#070304", "iris_style": "thorns",
        "skin":    ["#2a2226", "#433840", "#61545d", "#857680"],
        "blush":   ["#5a1a26", "#8a2236"],
        "shadow":  ["#22101e", "#431634", "#6a1a44"],
        "glitter": ["#ff4058"],
        "sclera":  ["#8a7f85", "#b8adb2", "#e0d6da"],
        "tear":    ["#b0303f"],
        "iris":    ["#7a0c1a", "#a8142a", "#d8243e", "#ff4d62", "#ffb3bb"],
        "shine":   ["#fff2f2"],
        "lash":    ["#6a5a62", "#ece2e6"],
        "liner":   ["#6e0f20", "#d0203e"],
        "brow":    ["#3e3036", "#5e4a52", "#86707a"],
        "crease":  ["#3e2a32"],
        "spark":   ["#3a1218", "#7a1f2c", "#ff6b7a"],
        "tearfx":  ["#7a0a18", "#ff2a44"],
    },
    # engraved amber: warm gold skin, bronze lids, iris cut in fine
    # concentric engraved rings like an old coin
    "tawny": {
        "background": "#070402", "iris_style": "engraved",
        "skin":    ["#3a2414", "#5c3a1f", "#85572d", "#b07a40"],
        "blush":   ["#8a4a2a", "#b8653a"],
        "shadow":  ["#4a2a10", "#7a4a1c", "#b8782c"],
        "glitter": ["#ffe6a8"],
        "sclera":  ["#8a8070", "#b8ad98", "#e6dcc4"],
        "tear":    ["#c98a5a"],
        "iris":    ["#5a3208", "#8a5410", "#c07e1c", "#e8a93a", "#ffdc90"],
        "shine":   ["#fff8e6"],
        "lash":    ["#8a6a48", "#f2dfc4"],
        "liner":   ["#8a4a12", "#e8922e"],
        "brow":    ["#4a321e", "#6e4c2e", "#96704a"],
        "crease":  ["#5a3a22"],
        "spark":   ["#4a3210", "#a07020", "#ffe08a"],
        "tearfx":  ["#9a7440", "#ffe8b8"],
    },
    # mechanical glass: cool silver skin, an iris of rotating glass aperture
    # blades that split light into colours, ringed by a turning gear
    "prism": {
        "background": "#04050a", "iris_style": "prism",
        "skin":    ["#1e2230", "#30364a", "#474f6a", "#646e8e"],
        "blush":   ["#4a3a7a", "#6a52b0"],
        "shadow":  ["#1c2a4a", "#2e4a7a", "#4a78b8"],
        "glitter": ["#e8fbff"],
        "sclera":  ["#7e8698", "#aeb6c8", "#e2e8f4"],
        "tear":    ["#7aa0d0"],
        "iris":    ["#22d3ee", "#a78bfa", "#f472b6", "#facc15", "#4ade80"],
        "shine":   ["#ffffff"],
        "lash":    ["#8e9ab4", "#eef3ff"],
        "liner":   ["#4a5a8a", "#9fb4ff"],
        "brow":    ["#3a4258", "#566080", "#7a86a8"],
        "crease":  ["#3a4258"],
        "spark":   ["#2a3a5a", "#6a8ad0", "#e0f0ff"],
        "tearfx":  ["#4a8ac8", "#c8f4ff"],
    },
}
THEME_ORDER = list(THEMES) + ["crimson"]   # crimson: one big 3D eye (see CrimsonRenderer)
FEATURES = [k for k in THEMES["azure"] if k not in ("background", "iris_style")]
L, NT = {}, {}           # layer index of each feature's first tone, and tone count
_n = 0
for _name in FEATURES:
    L[_name] = _n + 1
    NT[_name] = len(THEMES["azure"][_name])
    _n += NT[_name]
for _t in THEMES.values():
    assert all(len(_t[f]) == NT[f] for f in FEATURES), "themes need matching tone counts"


def theme_colors(name):
    """Flat colour list for a theme; a cell's layer value is 1 + index here."""
    if name == "crimson":
        return CRIMSON_PALETTE
    return [c for f in FEATURES for c in THEMES[name][f]]


def theme_background(name):
    return CRIMSON_BG if name == "crimson" else THEMES[name]["background"]


RAMP_SKIN = "  ..,,:;;"
RAMP_SHADOW = " .:;+"
RAMP_SCLERA = " .:::::"
RAMP_IRIS = " .:;=+xX#%@"
RAMP_SHINE = "  o*@@"
RAMP_BROW = " .-~=="

STOP_EVENT_NAME = "Local\\AsciiEyesWallpaper.Stop"
MUTEX_NAME = "Local\\AsciiEyesWallpaper.Instance"

# ------------------------------------------------------------------ win32 --
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LONG_PTR = ctypes.c_ssize_t
user32.FindWindowW.restype = wt.HWND
user32.FindWindowW.argtypes = [wt.LPCWSTR, wt.LPCWSTR]
user32.FindWindowExW.restype = wt.HWND
user32.FindWindowExW.argtypes = [wt.HWND, wt.HWND, wt.LPCWSTR, wt.LPCWSTR]
user32.SendMessageTimeoutW.restype = LONG_PTR
user32.SendMessageTimeoutW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM,
                                       wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_size_t)]
user32.SetParent.restype = wt.HWND
user32.SetParent.argtypes = [wt.HWND, wt.HWND]
user32.GetParent.restype = wt.HWND
user32.GetParent.argtypes = [wt.HWND]
user32.WindowFromPoint.restype = wt.HWND
user32.WindowFromPoint.argtypes = [wt.POINT]
user32.GetAncestor.restype = wt.HWND
user32.GetAncestor.argtypes = [wt.HWND, wt.UINT]
user32.SetWindowPos.argtypes = [wt.HWND, wt.HWND, ctypes.c_int, ctypes.c_int,
                                ctypes.c_int, ctypes.c_int, wt.UINT]
user32.GetWindowLongPtrW.restype = LONG_PTR
user32.GetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int]
user32.SetWindowLongPtrW.restype = LONG_PTR
user32.SetWindowLongPtrW.argtypes = [wt.HWND, ctypes.c_int, LONG_PTR]
user32.SetLayeredWindowAttributes.argtypes = [wt.HWND, wt.DWORD, ctypes.c_ubyte, wt.DWORD]
user32.GetWindowRect.argtypes = [wt.HWND, ctypes.POINTER(wt.RECT)]
user32.GetForegroundWindow.restype = wt.HWND
user32.GetClassNameW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindowVisible.argtypes = [wt.HWND]
user32.ShowWindow.argtypes = [wt.HWND, ctypes.c_int]
user32.GetWindow.restype = wt.HWND
user32.GetWindow.argtypes = [wt.HWND, wt.UINT]
user32.EnumWindows.argtypes = [ctypes.c_void_p, wt.LPARAM]
user32.MonitorFromPoint.restype = wt.HANDLE
user32.MonitorFromPoint.argtypes = [wt.POINT, wt.DWORD]
user32.MonitorFromWindow.restype = wt.HANDLE
user32.MonitorFromWindow.argtypes = [wt.HWND, wt.DWORD]
user32.SystemParametersInfoW.argtypes = [wt.UINT, wt.UINT, ctypes.c_void_p, wt.UINT]
kernel32.CreateEventW.restype = wt.HANDLE
kernel32.CreateEventW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR]
kernel32.OpenEventW.restype = wt.HANDLE
kernel32.OpenEventW.argtypes = [wt.DWORD, wt.BOOL, wt.LPCWSTR]
kernel32.SetEvent.argtypes = [wt.HANDLE]
kernel32.ResetEvent.argtypes = [wt.HANDLE]
kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
kernel32.CreateMutexW.restype = wt.HANDLE
kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, wt.BOOL, wt.LPCWSTR]

GWL_STYLE, GWL_EXSTYLE = -16, -20
WS_CHILD, WS_POPUP = 0x40000000, 0x80000000
WS_EX_LAYERED, WS_EX_TOOLWINDOW, WS_EX_NOACTIVATE = 0x80000, 0x80, 0x08000000
WS_EX_TRANSPARENT = 0x20
LWA_ALPHA = 0x2
SWP_NOSIZE, SWP_NOMOVE, SWP_NOACTIVATE, SWP_SHOWWINDOW = 0x1, 0x2, 0x10, 0x40
SMTO_NORMAL = 0x0
SPI_GETDESKWALLPAPER, SPI_SETDESKWALLPAPER = 0x73, 0x14
VK_LBUTTON, VK_SHIFT, VK_CONTROL, VK_MENU = 0x01, 0x10, 0x11, 0x12


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", wt.RECT),
                ("rcWork", wt.RECT), ("dwFlags", wt.DWORD)]


user32.GetMonitorInfoW.argtypes = [wt.HANDLE, ctypes.POINTER(MONITORINFO)]


def enable_dpi_awareness():
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor aware
    except Exception:
        try:
            user32.SetProcessDPIAware()
        except Exception:
            pass


def class_name(hwnd):
    buf = ctypes.create_unicode_buffer(256)
    user32.GetClassNameW(hwnd, buf, 256)
    return buf.value


def window_rect(hwnd):
    r = wt.RECT()
    user32.GetWindowRect(hwnd, ctypes.byref(r))
    return r


def primary_monitor():
    mon = user32.MonitorFromPoint(wt.POINT(0, 0), 1)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    user32.GetMonitorInfoW(mon, ctypes.byref(mi))
    m = mi.rcMonitor
    return m.left, m.top, m.right - m.left, m.bottom - m.top


def cursor_pos():
    p = wt.POINT()
    user32.GetCursorPos(ctypes.byref(p))
    return p.x, p.y


def key_down(vk):
    return bool(user32.GetAsyncKeyState(vk) & 0x8000)


def refresh_wallpaper():
    """Ask Windows to repaint the normal wallpaper (clears our last frame)."""
    buf = ctypes.create_unicode_buffer(520)
    user32.SystemParametersInfoW(SPI_GETDESKWALLPAPER, 520, buf, 0)
    user32.SystemParametersInfoW(SPI_SETDESKWALLPAPER, 0, buf, 0)


HWND_BOTTOM = wt.HWND(1)
GW_HWNDNEXT = 2
_hidden_workers = set()


def wallpaper_workers():
    progman = user32.FindWindowW("Progman", None)
    out, w = [], None
    while progman:
        w = user32.FindWindowExW(progman, w, "WorkerW", None)
        if not w:
            break
        out.append(w)
    return out


def keep_beneath_desktop(hwnd):
    """Re-hide the static wallpaper layer and stay at the bottom of the stack."""
    for w in wallpaper_workers():
        if user32.IsWindowVisible(w):
            user32.ShowWindow(w, 0)                          # SW_HIDE
        _hidden_workers.add(w)
    if user32.GetWindow(hwnd, GW_HWNDNEXT):                  # something got below us
        user32.SetWindowPos(hwnd, HWND_BOTTOM, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE)


def restore_desktop_wallpaper():
    """Show Windows' own wallpaper layer again."""
    for w in set(_hidden_workers) | set(wallpaper_workers()):
        if user32.IsWindow(w) and not user32.IsWindowVisible(w):
            user32.ShowWindow(w, 8)                          # SW_SHOWNA
    _hidden_workers.clear()


def attach_behind_icons(hwnd, x, y, w, h):
    """Re-parent `hwnd` so it sits between the wallpaper and the desktop icons.

    Handles both the classic desktop layout (icons in a top-level WorkerW) and
    the Windows 11 24H2+ layout (SHELLDLL_DefView + WorkerW inside Progman).
    Returns a short description of which method was used.
    """
    progman = user32.FindWindowW("Progman", None)
    if not progman:
        raise RuntimeError("Could not find the desktop (Progman) window")
    res = ctypes.c_size_t()
    # Ask explorer to spawn the WorkerW that sits behind the icons.
    user32.SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, SMTO_NORMAL, 1000, ctypes.byref(res))
    user32.SendMessageTimeoutW(progman, 0x052C, 0, 0, SMTO_NORMAL, 1000, ctypes.byref(res))

    ex = user32.GetWindowLongPtrW(hwnd, GWL_EXSTYLE)
    ex |= WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE

    defview = user32.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
    if defview:
        # Windows 11 24H2+ : Progman -> [SHELLDLL_DefView, WorkerW(wallpaper)].
        # Newer builds won't show other apps' windows placed inside Progman, so
        # instead we stay a normal window parked *beneath* the desktop and hide
        # the WorkerW that paints the static wallpaper. The desktop then shows
        # through to us, with the icons still on top. (Undone on exit.)
        user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex & ~WS_EX_LAYERED)
        user32.SetWindowPos(hwnd, HWND_BOTTOM, x, y, w, h, SWP_NOACTIVATE | SWP_SHOWWINDOW)
        keep_beneath_desktop(hwnd)
        return "beneath desktop (24H2+ layout)"

    style = user32.GetWindowLongPtrW(hwnd, GWL_STYLE)
    user32.SetWindowLongPtrW(hwnd, GWL_STYLE, (style & ~WS_POPUP) | WS_CHILD)

    # Classic layout: the WorkerW right after the one hosting the icons.
    found = []

    @ctypes.WINFUNCTYPE(wt.BOOL, wt.HWND, wt.LPARAM)
    def enum_cb(top, _):
        if user32.FindWindowExW(top, None, "SHELLDLL_DefView", None):
            w2 = user32.FindWindowExW(None, top, "WorkerW", None)
            if w2:
                found.append(w2)
        return True

    user32.EnumWindows(enum_cb, 0)
    worker = found[0] if found else progman
    user32.SetWindowLongPtrW(hwnd, GWL_EXSTYLE, ex)
    origin = window_rect(worker)
    user32.SetParent(hwnd, worker)
    user32.SetWindowPos(hwnd, None, x - origin.left, y - origin.top, w, h,
                        SWP_NOACTIVATE | SWP_SHOWWINDOW)
    return "workerw (classic layout)"


def foreground_covers_screen():
    """True when a fullscreen/maximised app hides the desktop (we can idle)."""
    fg = user32.GetForegroundWindow()
    if not fg or class_name(fg) in ("Progman", "WorkerW", "Shell_TrayWnd", ""):
        return False
    mon = user32.MonitorFromWindow(fg, 2)
    mi = MONITORINFO()
    mi.cbSize = ctypes.sizeof(MONITORINFO)
    if not user32.GetMonitorInfoW(mon, ctypes.byref(mi)):
        return False
    r, wa = window_rect(fg), mi.rcWork
    return r.left <= wa.left and r.top <= wa.top and r.right >= wa.right and r.bottom >= wa.bottom


# -------------------------------------------------------------- rendering --
def ramp_codes(s):
    return np.frombuffer(s.encode("ascii"), dtype=np.uint8)


def shade(b, ramp):
    idx = np.clip((b * (len(ramp) - 1) + 0.5).astype(np.int32), 0, len(ramp) - 1)
    return ramp[idx]


def ease(x):
    x = min(max(x, 0.0), 1.0)
    return x * x * (3 - 2 * x)


def line_char(dx, dy, cw, ch, horiz="-"):
    """Pick an ASCII stroke for a direction given in pixels."""
    a = math.degrees(math.atan2(-dy / ch, dx / cw)) % 180.0
    if a < 22.5 or a >= 157.5:
        return horiz
    if a < 67.5:
        return "/"
    if a < 112.5:
        return "|"
    return "\\"


def tone(name, b):
    """Map brightness b (array, 0..1) to one of a feature's colour tones."""
    n = NT[name]
    return (L[name] + np.clip((b * n).astype(np.int32), 0, n - 1)).astype(np.uint8)


DIR_CHARS = np.frombuffer(b"-/|\\", dtype=np.uint8)


class Eye:
    def __init__(self, cx, cy, ew, eh, side):
        self.cx, self.cy, self.ew, self.eh, self.side = cx, cy, ew, eh, side
        self.gx = self.gy = 0.0          # current gaze offset (px)
        self.smile = 0.0                 # 0..1, lower lid pushes up into a crescent

    # lid geometry as a function of t in [0,1] (0 = inner corner, 1 = outer)
    def corner(self, t):
        return self.cy + self.eh * 0.18 * (1 - 2 * t)

    def y_up(self, t):
        return self.corner(t) - self.eh * np.sin(np.pi * np.clip(t, 0, 1) ** 0.87) ** 0.75

    def y_lo(self, t):
        k = 0.55 - 0.62 * self.smile
        return self.corner(t) + self.eh * k * np.sin(np.pi * np.clip(t, 0, 1) ** 1.1) ** 0.9

    def y_close(self, t):
        k = 0.5 - 0.62 * self.smile
        return self.corner(t) + self.eh * k * np.sin(np.pi * np.clip(t, 0, 1) ** 1.1) ** 0.9

    def y_lid(self, t, o):
        yc = self.y_close(t)
        return yc + (self.y_up(t) - yc) * o

    def y_crease(self, t, o):
        tt = np.clip(t * 0.95 + 0.03, 0, 1)
        return self.y_up(t) - self.eh * 0.42 * np.sin(np.pi * tt) ** 0.6 + (1 - o) * self.eh * 0.2

    def x_of(self, t):
        return self.cx + self.side * self.ew * (2 * t - 1)


class Renderer:
    def __init__(self, cols, rows, cw, ch, x0, y0, width, height):
        self.cols, self.rows, self.cw, self.ch = cols, rows, cw, ch
        self.width, self.height = width, height
        self.Xc = x0 + (np.arange(cols) + 0.5) * cw
        self.Yr = y0 + (np.arange(rows) + 0.5) * ch
        self.ramp_skin = ramp_codes(RAMP_SKIN)
        self.ramp_shadow = ramp_codes(RAMP_SHADOW)
        self.ramp_sclera = ramp_codes(RAMP_SCLERA)
        self.ramp_iris = ramp_codes(RAMP_IRIS)
        self.ramp_shine = ramp_codes(RAMP_SHINE)
        self.ramp_brow = ramp_codes(RAMP_BROW)
        self.ramp_gothic = ramp_codes(" .:;!%&#@")
        self.ramp_glass = ramp_codes(" .:-=+*#")
        self.theme = THEMES[THEME]

        ew = min(width * 0.16, height * 0.29) * EYE_SCALE     # half-width of an eye
        eh = ew * 0.52                                        # half-height of the opening
        self.gap = gap = max(width * 0.215, ew * 1.4)
        cy = height * 0.55
        self.eyes = [Eye(width / 2 - gap, cy, ew, eh, -1),
                     Eye(width / 2 + gap, cy, ew, eh, +1)]
        self.R = eh * 1.0                                     # iris radius
        self.rng = random.Random(11)
        nrng = np.random.default_rng(7)
        self.noise = nrng.random((rows, cols))
        self.noise2 = nrng.random((rows, cols))

        # static skin filling the whole screen, lit like a close-up portrait:
        # shaded eye sockets, bright brow bones, nose bridge and cheekbones
        X, Y = self.Xc[None, :], self.Yr[:, None]
        nx = (X - width / 2) / (width / 2)
        ny = (Y - cy) / (height / 2)
        light = 0.62 - 0.3 * nx ** 2 - 0.3 * np.clip(ny, 0, None) ** 2 - 0.25 * np.clip(-ny, 0, None) ** 2
        blush = np.zeros((rows, cols))
        for e in self.eyes:
            def blob(dx, dy, sx, sy):
                return np.exp(-(((X - (e.cx + e.side * dx)) / sx) ** 2 + ((Y - (e.cy + dy)) / sy) ** 2))
            light = light - 0.45 * blob(0, -eh * 0.35, ew * 1.2, eh * 1.9)      # eye socket
            light = light + 0.35 * blob(ew * 0.15, -eh * 3.0, ew * 1.1, eh * 0.55)  # brow bone
            cheek = blob(ew * 0.2, eh * 2.8, ew * 0.95, eh * 1.0)
            light = light + 0.3 * cheek
            blush = np.maximum(blush, cheek)
        bridge = np.exp(-((X - width / 2) / (ew * 0.3)) ** 2) * np.clip((Y - (cy - eh * 2.4)) / (eh * 2), 0, 1)
        sides = np.exp(-((np.abs(X - width / 2) - ew * 0.42) / (ew * 0.14)) ** 2) * np.clip((Y - cy) / (eh * 2), 0, 1)
        light = np.clip(light + 0.35 * bridge - 0.25 * sides, 0, 1)
        self.light_map = light
        n = self.noise
        b = np.clip(light * 1.35, 0, 1) * (0.3 + 0.7 * n)
        codes = shade(np.clip(b, 0, 1), self.ramp_skin)
        layer = np.where(codes != 32, tone("skin", np.clip(light * (0.75 + 0.5 * self.noise2), 0, 0.99)), 0)
        rosy = (codes != 32) & (blush * (0.6 + 0.6 * self.noise2) > 0.5)
        layer[rosy] = tone("blush", np.clip(blush, 0, 0.99))[rosy]
        self.base_codes = codes.astype(np.uint8)
        self.base_layer = layer.astype(np.uint8)
        self.codes = self.base_codes.copy()
        self.layer = self.base_layer.copy()

        # ambient sparkles drifting up through the dark, and the cursor trail
        self.motes = [self.new_mote(anywhere=True) for _ in range(MOTES)]
        self.trail = []
        self.tears, self.streaks = [], []

    # -- particles ------------------------------------------------------------
    def new_mote(self, anywhere=False):
        r = self.rng
        return [r.uniform(0, self.width),
                r.uniform(0, self.height) if anywhere else self.height + r.uniform(0, 40),
                r.uniform(6, 22),            # rise speed px/s
                r.uniform(0, 6.28),          # phase
                r.uniform(0.6, 2.2)]         # twinkle speed

    def update_particles(self, st):
        dt, now = st["dt"], st["time"]
        for m in self.motes:
            m[1] -= m[2] * dt
            m[0] += math.sin(now * 0.4 + m[3]) * 6 * dt
            if m[1] < -20:
                m[:] = self.new_mote()
        if CURSOR_TRAIL and st.get("cursor") and st.get("moving"):
            cx, cy = st["cursor"]
            if 0 <= cx < self.width and 0 <= cy < self.height:
                r = self.rng
                for _ in range(2):
                    self.trail.append([cx + r.uniform(-12, 12), cy + r.uniform(-10, 10),
                                       r.uniform(-15, 15), r.uniform(5, 35), 1.0])
        for p in self.trail:
            p[0] += p[2] * dt
            p[1] += p[3] * dt
            p[4] -= dt / 0.9
        self.trail = [p for p in self.trail if p[4] > 0][-160:]

    def draw_particles(self, st):
        now = st["time"]
        codes, layer, base = self.codes, self.layer, self.base_codes
        for x, y, _, ph, sp in self.motes:
            c = int((x - self.Xc[0]) / self.cw + 0.5)
            r = int((y - self.Yr[0]) / self.ch + 0.5)
            if 0 <= r < self.rows and 0 <= c < self.cols and base[r, c] == 32:
                b = 0.5 + 0.5 * math.sin(now * sp + ph)
                if b > 0.15:
                    codes[r, c] = b".+*"[min(2, int(b * 3))]
                    layer[r, c] = L["spark"] + min(2, int(b * 3))
        for x, y, _, _, life in self.trail:
            c = int((x - self.Xc[0]) / self.cw + 0.5)
            r = int((y - self.Yr[0]) / self.ch + 0.5)
            if 0 <= r < self.rows and 0 <= c < self.cols:
                k = min(2, int(life * 3))
                codes[r, c] = b".+*"[k]
                layer[r, c] = L["spark"] + k if k < 2 else L["glitter"]

    # -- drawing helpers ------------------------------------------------------
    def put(self, x, y, char, layer):
        c = int((x - self.Xc[0]) / self.cw + 0.5)
        r = int((y - self.Yr[0]) / self.ch + 0.5)
        if 0 <= r < self.rows and 0 <= c < self.cols:
            self.codes[r, c] = ord(char)
            self.layer[r, c] = layer

    def stroke(self, pts, layer, horiz="-"):
        n = len(pts)
        for i in range(n):
            a = pts[max(i - 1, 0)]
            b = pts[min(i + 1, n - 1)]
            lay = layer(i / max(n - 1, 1)) if callable(layer) else layer
            self.put(pts[i][0], pts[i][1],
                     line_char(b[0] - a[0], b[1] - a[1], self.cw, self.ch, horiz), lay)

    def lash(self, bx, by, ang0, curl, length, flip, layer):
        """A curved lash. Angles are measured from straight up (+ = clockwise)."""
        pts, x, y = [], bx, by
        steps = max(3, int(length / (self.ch * 0.35)))
        ds = length / steps
        for i in range(steps + 1):
            pts.append((x, by + (y - by) * flip))
            a = ang0 + curl * (i / steps) ** 1.5
            x += math.sin(a) * ds
            y -= math.cos(a) * ds
        self.stroke(pts[1:], layer)

    # -- iris styles ----------------------------------------------------------
    # each one fills the `iris` cells (the pupil is cut out afterwards)
    def iris_fibers(self, codes, layer, iris, rr, th, radial, tangent, lidshade, pr, now, light):
        """Azure: woven base, radial fibres, flower collarette, dark limbal ring."""
        f1 = np.sin(th * 30 + 2.6 * np.sin(rr * 9 + th * 3))
        f2 = np.sin(th * 9 - rr * 6 + now * 0.2)
        ib = 0.45 + 0.2 * f1 + 0.1 * f2
        ib -= 0.22 * (np.sin(th * 6 + rr * 11) > 0.85)            # crypts
        ib = np.clip(ib, 0.12, 1) * lidshade
        codes[iris] = shade(np.clip(ib, 0, 1), self.ramp_iris)[iris]
        layer[iris] = tone("iris", np.clip(ib * 0.95, 0, 0.99))[iris]

        warp = 1.4 * np.sin(rr * 7 + th * 2) + 0.6 * np.sin(th * 5)
        vein = 0.5 + 0.5 * np.cos(th * 22 + warp)
        veins = iris & (vein > 0.8) & (rr > pr + 0.12) & (rr < 0.86)
        codes[veins] = radial[veins]
        layer[veins] = tone("iris", np.clip(0.55 + 0.45 * lidshade, 0, 0.99))[veins]

        col = iris & (rr < pr + 0.13)
        petal = np.cos(th * 11 + 0.5 * np.sin(now * 0.3)) > -0.1
        codes[col] = np.where(petal, ord("*"), ord(":"))[col]
        layer[col] = tone("iris", np.where(petal, 0.99, 0.6) * lidshade)[col]

        ring = iris & (rr >= 0.88)
        codes[ring] = ord("#")
        layer[ring] = L["iris"]

    def iris_thorns(self, codes, layer, iris, rr, th, radial, tangent, lidshade, pr, now, light):
        """Carmine: smouldering crimson with a crown of thorns around a slit pupil."""
        ib = 0.42 + 0.22 * np.sin(th * 26 + 2.0 * np.sin(rr * 8 - now * 0.4))
        ib = np.clip(ib, 0.15, 1) * lidshade
        codes[iris] = shade(np.clip(ib, 0, 1), self.ramp_gothic)[iris]
        layer[iris] = tone("iris", np.clip(ib * 0.85, 0, 0.99))[iris]

        # thorns burst outward from the pupil; four long, eight short
        spike = (0.12 + 0.62 * np.abs(np.cos(th * 2 + now * 0.12)) ** 10
                 + 0.32 * np.abs(np.cos(th * 6 - now * 0.08)) ** 14)
        thorn = iris & (rr < spike + 0.08) & (rr > 0.1)
        codes[thorn] = radial[thorn]
        layer[thorn] = tone("iris", np.clip(0.7 + 0.35 * lidshade - 0.2 * rr, 0, 0.99))[thorn]

        # embers glowing around the slit
        glow = iris & (rr < 0.2 + 0.03 * np.sin(now * 3))
        codes[glow] = ord("%")
        layer[glow] = L["iris"] + NT["iris"] - 1

        ring = iris & (rr >= 0.85)
        codes[ring] = np.where(rr >= 0.94, ord("#"), ord("&"))[ring]
        layer[ring] = L["iris"]

    def iris_engraved(self, codes, layer, iris, rr, th, radial, tangent, lidshade, pr, now, light):
        """Tawny: amber cut in fine concentric rings that catch the cursor's light."""
        lx, ly, lk = light
        facing = 0.5 + 0.5 * (np.cos(th) * lx + np.sin(th) * ly) * lk   # 1 = facing the light
        codes[iris] = ord(".")
        layer[iris] = tone("iris", np.clip(0.25 * lidshade, 0, 0.99))[iris]

        rings = np.sin(rr * 40 + 0.9 * np.sin(th * 6))
        cut = iris & (rings > 0.3) & (rr > pr + 0.06)
        codes[cut] = tangent[cut]
        b = (0.3 + 0.45 * facing + 0.25 * (rings > 0.8)) * lidshade
        layer[cut] = tone("iris", np.clip(b, 0, 0.99))[cut]

        spokes = iris & (np.cos(th * 16) > 0.94) & (rr > pr + 0.1) & (rr < 0.8)
        codes[spokes] = radial[spokes]
        layer[spokes] = tone("iris", np.clip((0.6 + 0.4 * facing) * lidshade, 0, 0.99))[spokes]

        col = iris & (rr < pr + 0.09)
        codes[col] = ord("=")
        layer[col] = L["iris"] + NT["iris"] - 1

        ring = iris & (rr >= 0.88)
        codes[ring] = ord("#")
        layer[ring] = L["iris"]

    def iris_prism(self, codes, layer, iris, rr, th, radial, tangent, lidshade, pr, now, light):
        """Prism: rotating glass aperture blades in shifting colours, with a gear rim."""
        blades = 9
        a = (th + now * 0.25) % (2 * np.pi) / (2 * np.pi / blades)
        seg = a.astype(np.int32)
        frac = a - seg
        hue = (seg + int(now * 0.8)) % NT["iris"]
        b = (0.35 + 0.55 * (1 - frac)) * lidshade
        codes[iris] = shade(np.clip(b, 0, 1), self.ramp_glass)[iris]
        layer[iris] = (L["iris"] + hue)[iris].astype(np.uint8)

        edge = iris & (frac < 0.14) & (rr > pr) & (rr < 0.84)
        codes[edge] = radial[edge]
        layer[edge] = L["sclera"] + NT["sclera"] - 1

        rim = iris & (rr >= 0.84)
        teeth = ((th - now * 0.4) * 30 / (2 * np.pi)) % 1 < 0.5
        codes[rim] = np.where(teeth, ord("#"), ord("="))[rim]
        layer[rim] = np.where(teeth, L["sclera"] + 1, L["sclera"])[rim].astype(np.uint8)

        hub = iris & (rr < pr + 0.08)
        codes[hub] = tangent[hub]
        layer[hub] = L["sclera"] + NT["sclera"] - 1

    # -- cursor light on the skin ----------------------------------------------
    def draw_light(self, st):
        cur = st.get("cursor")
        if not (CURSOR_LIGHT and cur):
            return
        cx, cy = cur
        rad = self.height * 0.18
        c0 = max(0, int((cx - rad * 1.8 - self.Xc[0]) / self.cw))
        c1 = min(self.cols, int((cx + rad * 1.8 - self.Xc[0]) / self.cw) + 1)
        r0 = max(0, int((cy - rad * 1.8 - self.Yr[0]) / self.ch))
        r1 = min(self.rows, int((cy + rad * 1.8 - self.Yr[0]) / self.ch) + 1)
        if c0 >= c1 or r0 >= r1:
            return
        X, Y = self.Xc[None, c0:c1], self.Yr[r0:r1, None]
        boost = 0.5 * np.exp(-((X - cx) ** 2 + (Y - cy) ** 2) / rad ** 2)
        base = self.base_layer[r0:r1, c0:c1]
        skin = (base == 0) | ((base >= L["skin"]) & (base < L["skin"] + NT["skin"]))
        m = skin & (boost > 0.03)
        lt = np.clip(self.light_map[r0:r1, c0:c1] + boost, 0, 1)
        n, n2 = self.noise[r0:r1, c0:c1], self.noise2[r0:r1, c0:c1]
        nc = shade(np.clip(lt * 1.35, 0, 1) * (0.3 + 0.7 * n), self.ramp_skin)
        nl = np.where(nc != 32, tone("skin", np.clip(lt * (0.75 + 0.5 * n2), 0, 0.99)), 0)
        self.codes[r0:r1, c0:c1][m] = nc[m]
        self.layer[r0:r1, c0:c1][m] = nl[m]

    # -- tears -----------------------------------------------------------------
    def spawn_tear(self, i):
        e = self.eyes[i]
        t = self.rng.choice((0.2, 0.3, 0.72, 0.8))
        self.tears.append({"eye": i, "t": t, "x": float(e.x_of(t)), "y": 0.0,
                           "vy": 0.0, "age": 0.0, "cell": None})

    def update_tears(self, st):
        dt = st["dt"]
        for tr in self.tears:
            e = self.eyes[tr["eye"]]
            tr["age"] += dt
            if tr["age"] < 1.6:                       # welling up on the lower lid
                tr["y"] = float(e.y_lo(tr["t"])) + self.ch * 0.5
            else:                                     # rolling down the cheek
                tr["vy"] = min(tr["vy"] + 50 * dt, 60)
                tr["y"] += tr["vy"] * dt
                tr["x"] += math.sin(tr["age"] * 2.3) * 4 * dt
                cell = (int((tr["y"] - self.Yr[0]) / self.ch + 0.5),
                        int((tr["x"] - self.Xc[0]) / self.cw + 0.5))
                if cell != tr["cell"]:
                    tr["cell"] = cell
                    self.streaks.append([cell[0], cell[1], 1.0])
        self.tears = [tr for tr in self.tears if tr["y"] < self.height + 20]
        for s in self.streaks:
            s[2] -= dt / 6.0
        self.streaks = [s for s in self.streaks if s[2] > 0]

    def draw_tears(self, st):
        for r, c, life in self.streaks:
            if 0 <= r < self.rows and 0 <= c < self.cols:
                self.codes[r, c] = ord("|" if life > 0.6 else ":" if life > 0.3 else ".")
                self.layer[r, c] = L["tearfx"]
        for tr in self.tears:
            a = tr["age"]
            ch = "." if a < 0.5 else "o" if a < 1.1 else "O" if a < 1.6 else "o"
            self.put(tr["x"], tr["y"], ch, L["tearfx"] + 1)

    # -- frame ---------------------------------------------------------------
    def render(self, st):
        np.copyto(self.codes, self.base_codes)
        np.copyto(self.layer, self.base_layer)
        self.draw_light(st)
        self.update_particles(st)
        self.draw_particles(st)
        for i, e in enumerate(self.eyes):
            self.render_eye(e, st, i)
        if TEARS:
            if st.get("tear") is not None:
                self.spawn_tear(st["tear"])
            self.update_tears(st)
            self.draw_tears(st)
        return self.codes, self.layer

    def render_eye(self, e, st, i):
        o, R = st["open"][i], self.R
        ew, eh, side = e.ew, e.eh, e.side
        cw, ch = self.cw, self.ch
        now = st["time"]
        lift = st["brow"][i] * eh * 0.4

        # ---- per-cell fields inside a bounding box --------------------------
        c0 = max(0, int((e.cx - ew * 1.5 - self.Xc[0]) / cw))
        c1 = min(self.cols, int((e.cx + ew * 1.5 - self.Xc[0]) / cw) + 2)
        r0 = max(0, int((e.cy - eh * 3.4 - max(lift, 0) - self.Yr[0]) / ch))
        r1 = min(self.rows, int((e.cy + eh * 1.2 - self.Yr[0]) / ch) + 2)
        if c0 >= c1 or r0 >= r1:
            return
        X = self.Xc[None, c0:c1]
        Y = self.Yr[r0:r1, None]
        codes = self.codes[r0:r1, c0:c1]
        layer = self.layer[r0:r1, c0:c1]
        noise = self.noise[r0:r1, c0:c1]
        noise2 = self.noise2[r0:r1, c0:c1]

        u = (X - e.cx) / ew * side          # -1 inner corner .. +1 outer corner
        t = (u + 1) / 2
        tc = np.clip(t, 0, 1)
        y_lid = e.y_lid(tc, o)
        y_lo = e.y_lo(tc)
        y_cr = e.y_crease(tc, o)
        in_u = (u > -1) & (u < 1)

        # brow: filled, tapering, high arch toward the outer third
        p = (u + 1.0) / 2.3
        yb = (e.cy - eh * 2.15 - lift - eh * 0.6 * np.sin(np.pi * np.clip(p, 0, 1) ** 1.36)
              + eh * 0.25 * (1 - p))
        thick = eh * (0.34 * np.clip(1 - p, 0, 1) ** 0.8 + 0.06)
        dist = np.abs(Y - yb) / (thick / 2 + 1e-6)
        brow = (p > 0) & (p < 1) & ((dist < 1) | (np.abs(Y - yb) < ch * 0.5))
        bb = (1 - 0.6 * dist) * (0.55 + 0.45 * noise) * (0.7 + 0.3 * np.clip(1 - p, 0, 1))
        codes[brow] = shade(np.clip(bb, 0.2, 1), self.ramp_brow)[brow]
        hair = brow & (p < 0.07)                               # upward hairs at the head
        codes[hair] = ord("/" if side > 0 else "\\")
        codes[hair & (noise > 0.6)] = ord("|")
        layer[brow] = tone("brow", np.clip(bb, 0, 0.99))[brow]

        # eyeshadow: rose at the lash line fading to plum, with twinkling glitter
        top = y_cr - eh * 0.7
        lid = (Y < y_lid) & (Y > top) & (u > -1.02) & (u < 1.35)
        s = np.clip((Y - top) / np.maximum(y_lid - top, 1), 0, 1)
        outer = np.clip(0.45 + 0.7 * t, 0, 1.15) * np.clip((1.35 - u) / 0.35, 0, 1)
        sb = (0.05 + 0.8 * s ** 2) * outer * (0.6 + 0.5 * noise)
        sh = lid & (sb > 0.3)
        codes[sh] = shade(np.clip(sb, 0, 1), self.ramp_shadow)[sh]
        layer[sh] = tone("shadow", np.clip(s * 1.1 * outer, 0, 0.99))[sh]
        glit = lid & (s > 0.35) & (np.sin(now * (1.5 + 2 * noise2) + noise * 60) > 0.985)
        codes[glit] = ord("*")
        layer[glit] = L["glitter"]

        # eye opening
        inside = in_u & (Y > y_lid) & (Y < y_lo)
        if o > 0.04 and inside.any():
            # only do the iris maths over the visible part of the eye
            rs = np.nonzero(inside.any(axis=1))[0]
            cs = np.nonzero(inside.any(axis=0))[0]
            sr, sx_ = slice(rs[0], rs[-1] + 1), slice(cs[0], cs[-1] + 1)
            X, Y, u, y_lid = X[:, sx_], Y[sr], u[:, sx_], y_lid[:, sx_]
            inside, codes, layer = inside[sr, sx_], codes[sr, sx_], layer[sr, sx_]
            ix = e.cx + e.gx
            iy = e.cy + e.gy - eh * 0.08
            dx, dy = X - ix, Y - iy
            rr = np.hypot(dx, dy) / R
            th = np.arctan2(dy, dx)
            lidshade = 0.45 + 0.55 * np.clip((Y - y_lid) / (eh * 0.6), 0, 1)

            # sclera (calm fill, shaded under the lid and toward the corners)
            sc = (1 - 0.6 * np.abs(u) ** 3) * lidshade
            sc_m = inside & (rr >= 1)
            codes[sc_m] = shade(np.clip(sc, 0, 1), self.ramp_sclera)[sc_m]
            layer[sc_m] = tone("sclera", np.clip(sc, 0, 0.99))[sc_m]
            layer[sc_m & (u < -0.84)] = L["tear"]

            # iris in the current theme's style
            pr = st["pupil"]
            light = st["light"][i]
            style = self.theme["iris_style"]
            ang = np.degrees(np.arctan2(-dy / ch, dx / cw)) % 180.0
            radial = DIR_CHARS[((ang + 22.5) // 45).astype(np.int32) % 4]
            tangent = DIR_CHARS[((ang + 112.5) // 45).astype(np.int32) % 4]
            iris = inside & (rr < 1)
            getattr(self, "iris_" + style)(codes, layer, iris, rr, th, radial, tangent,
                                           lidshade, pr, now, light)

            # pupil: a black hole (a vertical slit for the gothic eye)
            if style == "thorns":
                w = R * max(pr * 0.55, 0.07)
                pup = inside & (np.hypot(dx / w, dy / (R * pr * 2.0)) < 1)
            else:
                pup = inside & (rr < pr)
            codes[pup] = 32
            layer[pup] = 0

            # reflections: the cursor is the light, so the catch-light slides
            # toward it and a faint second glint sits on the opposite side
            lx, ly, lk = light
            hxd = -0.66 + (lx - -0.66) * lk
            hyd = -0.75 + (ly - -0.75) * lk
            nrm = math.hypot(hxd, hyd) or 1.0
            hxd, hyd = hxd / nrm, hyd / nrm
            hx, hy = ix + hxd * 0.42 * R, iy + hyd * 0.42 * R
            hd = np.hypot(X - hx, (Y - hy) * 1.1) / (0.2 * R)
            shine = inside & (hd < 1)
            codes[shine] = shade(np.clip(1.2 - hd, 0, 1), self.ramp_shine)[shine]
            layer[shine] = L["shine"]
            if style == "prism":            # glass splits the light into colours
                for k, (ox, oy) in enumerate(((0.26, 0.0), (-0.24, 0.08), (0.05, 0.24))):
                    self.put(hx + ox * R, hy + oy * R, "+",
                             L["iris"] + (k + int(now * 2)) % NT["iris"])
            sx, sy = ix - hxd * 0.45 * R, iy - hyd * 0.45 * R
            ts_ = min(max(((sx - e.cx) / ew * side + 1) / 2, 0), 1)
            if e.y_lid(ts_, o) + ch * 0.5 < sy < e.y_lo(ts_) - ch * 0.5:
                self.put(sx, sy, "o", L["shine"])

        # ---- strokes -------------------------------------------------------
        ts = np.linspace(0.0, 1.0, max(16, int(ew * 2 / (cw * 0.5))))

        def curve(fn, keep):
            vs = ts[keep(ts)]
            return list(zip(e.x_of(vs).tolist(), fn(vs).tolist()))

        # crease (soft)
        self.stroke(curve(lambda v: e.y_crease(v, o), lambda v: (v > 0.15) & (v <= 0.97)),
                    L["crease"], horiz="~")

        # lower lid + short lower lashes on the outer half
        self.stroke(curve(e.y_lo, lambda v: (v > 0.05) & (v < 0.98)),
                    L["crease"], horiz="_")
        for v in np.linspace(0.45, 0.96, 7):
            bx, by = e.x_of(v), float(e.y_lo(v)) + ch * 0.4
            self.lash(bx, by, math.pi - side * (0.25 + 0.55 * v), -side * 0.2,
                      eh * (0.18 + 0.25 * v), 1.0, L["lash"])

        # upper lash line: deep pink at the inner corner, hot pink at the outer
        self.stroke(curve(lambda v: e.y_lid(v, o), lambda v: v > 0.02),
                    lambda q: L["liner"] + (1 if q > 0.45 else 0), horiz="_")
        # winged liner (fixed to the skin, so it stays put while blinking)
        cx1, cy1 = e.x_of(1.0), float(e.corner(1.0))
        wx, wy = e.cx + side * ew * 1.3, cy1 - eh * 0.5
        n = 8
        self.stroke([(cx1 + (wx - cx1) * k / n, cy1 + (wy - cy1) * k / n) for k in range(n + 1)],
                    L["liner"] + 1, horiz="_")

        # upper lashes: clumps of two strands that meet at the tip, sweeping
        # outward and curling; they flip down when the eye closes
        flip = -0.6 + 1.6 * o
        shrink = max(0.3, abs(flip)) ** 0.7       # lashes foreshorten mid-blink
        for v in np.linspace(0.18, 1.0, 9):
            bx, by = e.x_of(v), float(e.y_lid(v, o))
            ang = side * (-0.05 + 0.5 * v ** 1.3)
            length = eh * (0.28 + 0.62 * v ** 1.5) * shrink
            self.lash(bx, by, ang, side * 0.45, length, flip, L["lash"] + 1)
            if v > 0.3:
                self.lash(bx - side * cw * 1.2, by, ang + side * 0.12, side * 0.4,
                          length * 0.8, flip, L["lash"])


# --------------------------------------------------------------- behaviour --
# ----------------------------------------------------------- crimson eye --
# One huge 3D eyeball in gothic crimson ink. The sphere projection, iris
# texture, shattered-glass iris, veined sclera and ink lashes are adapted from
# "crimson-ascii-eye" by Deathmetal-1 (MIT License):
#   https://github.com/Deathmetal-1/crimson-ascii-eye
CRIMSON_BG = "#030304"
CRIMSON_PALETTE = (["#1c0305", "#3a0509", "#5e080e", "#860c16", "#b0131f", "#d81f2d", "#ff3a48"]
                   + ["#262022", "#4a4244", "#787072", "#a8a0a2", "#d6d0d1", "#ffffff"]
                   + ["#c4747e", "#f2b4ba"])
RAMP_INK = ramp_codes(" .,:;!/|\\~+-=?*#%@MW&8$")
_crimson_tex = None


def _smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0 + 1e-8), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def _hash_noise(x, y, seed=0.0):
    n = (np.sin(x * 2.3 + y * 3.1 + seed) * 0.45
         + np.cos(x * 5.7 - y * 4.9 + seed * 1.6) * 0.30
         + np.sin(x * 13.1 + y * 11.7 - seed * 2.1) * 0.15
         + np.cos(x * 27.3 - y * 23.9 + seed * 0.7) * 0.10)
    return 0.5 + 0.5 * n


def crimson_texture(size=512):
    """Procedural gothic iris + skin texture (no image files)."""
    global _crimson_tex
    if _crimson_tex is not None:
        return _crimson_tex
    lin = np.linspace(0.0, 1.0, size, dtype=np.float32)
    u, v = np.meshgrid(lin, lin)
    du, dv = u - 0.5, v - 0.5
    rad = np.sqrt(du * du + dv * dv)
    ang = np.arctan2(dv, du)
    n1 = _hash_noise(u * 6.5, v * 6.5, 1.3)
    n2 = _hash_noise(u * 14.0, v * 14.0, 3.7)
    n3 = _hash_noise(u * 29.0, v * 29.0, 7.1)
    fbm = 0.52 * n1 + 0.32 * n2 + 0.16 * n3
    rays = (0.48 * np.abs(np.sin(ang * 8.0 + n1 * 1.4)) ** 3.0
            + 0.36 * np.abs(np.cos(ang * 15.0 - rad * 18.0)) ** 4.0
            + 0.28 * np.abs(np.sin(ang * 27.0 + np.sin(rad * 22.0) * 1.8)) ** 2.0)
    iris = np.clip(0.28 + 0.52 * fbm + 0.42 * rays - 0.38 * np.exp(-((rad - 0.17) ** 2) / 0.008), 0, 1)
    cheek = np.exp(-(((u - 0.26) ** 2) / 0.08 + ((v - 0.78) ** 2) / 0.06)) * 0.42
    brow = np.exp(-(((u - 0.72) ** 2) / 0.10 + ((v - 0.22) ** 2) / 0.05)) * 0.24
    skin = np.clip(fbm * 0.88 + cheek + brow - 0.16, 0, 1)
    k = _smoothstep(0.38, 0.30, rad)
    tex = np.empty((size, size, 3), np.float32)
    tex[..., 0] = np.clip(0.42 + 0.58 * iris, 0, 1) * k + np.clip(skin * 1.12, 0, 1) * (1 - k)
    tex[..., 1] = np.clip((iris - 0.24) * 1.05, 0, 1) * k + np.clip((skin - 0.28) * 1.25, 0, 1) * (1 - k)
    tex[..., 2] = np.clip((iris - 0.22) * 1.08, 0, 1) * k + np.clip((skin - 0.26) * 1.25, 0, 1) * (1 - k)
    _crimson_tex = tex
    return tex


class CrimsonRenderer:
    """A single raycast 3D eyeball filling the screen, driven by the Brain."""

    def __init__(self, cols, rows, cw, ch, x0, y0, width, height):
        self.cols, self.rows = cols, rows
        self.width, self.height = width, height
        X = (x0 + (np.arange(cols) + 0.5) * cw)[None, :]
        Y = (y0 + (np.arange(rows) + 0.5) * ch)[:, None]
        S = min(height * 0.55, width * 0.3) * EYE_SCALE
        cx, cy = width / 2, height / 2
        self.ax = np.broadcast_to((X - cx) / S, (rows, cols)).astype(np.float32)
        self.ay = np.broadcast_to((Y - cy) / S, (rows, cols)).astype(np.float32)
        # the Brain treats this like one eye of the pair
        self.eyes = [Eye(cx, cy, S * 1.3, S * 0.6, 1)]
        self.gap = S * 0.5
        self.S = S
        self.tex = crimson_texture()
        self.th, self.tw = self.tex.shape[:2]
        rs = 1.18
        r2 = self.ax ** 2 + self.ay ** 2
        self.nz = np.sqrt(np.maximum(0.0, rs * rs - r2)) / rs
        self.nx, self.ny = self.ax / rs, self.ay / rs
        rng = np.random.default_rng(666)
        self.grain = rng.uniform(-0.06, 0.06, (rows, cols)).astype(np.float32)
        # skin fades out into the dark away from the eye; faint ink specks beyond
        self.skin_fade = np.clip(1.5 - ((self.ax / 1.9) ** 2 + (self.ay / 1.15) ** 2), 0, 1) ** 1.5
        self.specks = rng.random((rows, cols)) > 0.985
        self.yaw = self.pitch = self.vyaw = self.vpitch = 0.0
        self.pupil_scale = 1.0
        self.click = 0.0
        self.glitch = 0.0
        self.codes = np.zeros((rows, cols), np.uint8)
        self.layer = np.zeros((rows, cols), np.uint8)

    def sample(self, u, v):
        ix = np.clip((u * (self.tw - 1)).astype(np.int32), 0, self.tw - 1)
        iy = np.clip((v * (self.th - 1)).astype(np.int32), 0, self.th - 1)
        return self.tex[iy, ix]

    def render(self, st):
        dt, t = st["dt"], st["time"]
        e = self.eyes[0]
        if st.get("tear") is not None:              # poked in the eye
            self.click, self.glitch = 1.0, 1.0
        elif st.get("click"):
            self.click, self.glitch = max(self.click, 0.6), max(self.glitch, 0.7)
        self.click = max(0.0, self.click - dt * 2.2)
        self.glitch = max(0.0, self.glitch - dt * 3.5)

        # gaze target from the Brain, then a slightly springy eyeball
        des_yaw = float(np.clip(e.gx / (e.ew * 0.5) * 0.62, -0.62, 0.62))
        des_pitch = float(np.clip(e.gy / (e.eh * 0.55) * 0.46, -0.46, 0.46))
        k, d = 78.0, 14.5
        self.vyaw += ((des_yaw - self.yaw) * k - self.vyaw * d) * dt
        self.vpitch += ((des_pitch - self.pitch) * k - self.vpitch * d) * dt
        self.yaw += self.vyaw * dt
        self.pitch += self.vpitch * dt
        yaw, pitch = self.yaw, self.pitch

        cxp, cyp = st["cursor"]
        prox = float(np.clip(1 - math.hypot(cxp - e.cx, cyp - e.cy) / (self.S * 1.4), 0, 1))
        threat = float(np.clip(prox * 0.85 + self.click * 0.9, 0, 1.2))
        des_pupil = 1.12 - 0.46 * prox - 0.25 * self.click + (st["pupil"] - 0.3) * 1.5
        self.pupil_scale += (des_pupil - self.pupil_scale) * min(1.0, dt * 11.0)
        lid_open = float(np.clip((0.72 - 0.14 * self.click - 0.06 * prox) * st["open"][0], 0.0, 0.88))

        # --- eyeball ----------------------------------------------------------
        cyw, syw = math.cos(-yaw), math.sin(-yaw)
        cp, sp = math.cos(pitch), math.sin(pitch)
        x1 = self.nx * cyw + self.nz * syw
        z1 = -self.nx * syw + self.nz * cyw
        y2 = self.ny * cp - z1 * sp
        z2 = self.ny * sp + z1 * cp
        ps = 0.54 / np.maximum(0.35, z2 + 0.50)
        ui, vi = 0.5 + x1 * ps, 0.5 + y2 * ps
        du, dv = ui - 0.5, vi - 0.5
        rad = np.sqrt(du * du + dv * dv)
        ang = np.arctan2(dv, du)
        iris_outer = 0.34
        pupil_r = 0.135 * self.pupil_scale
        warp = _smoothstep(iris_outer, 0.06, rad)
        radw = np.where(rad < iris_outer,
                        rad * (1 + warp * (1 / max(0.48, self.pupil_scale) - 1) * 0.52), rad)
        ref = self.sample(0.5 + np.cos(ang) * radw, 0.5 + np.sin(ang) * radw)
        ref_lum = 0.30 * ref[..., 0] + 0.59 * ref[..., 1] + 0.11 * ref[..., 2]
        in_pupil = rad < pupil_r
        in_limbal = (rad >= iris_outer - 0.032) & (rad < iris_outer + 0.014)
        in_sclera = rad >= iris_outer

        veins = (np.abs(np.sin(ang * 14 + np.sin(rad * 22) * 2.2)) ** 9) * _smoothstep(iris_outer, iris_outer + 0.2, rad)
        splat = _hash_noise(ui * 22, vi * 22, 3.1)
        scratch = (np.abs(np.sin(vi * 95 + np.cos(ui * 12))) > 0.96) & (splat > 0.62)
        dots = (splat > 0.87) | scratch
        sh = np.clip(0.95 - (rad - iris_outer) * 1.15 - 0.18 * (1 - self.nz), 0.22, 1.0)
        sc_r = np.where(dots, 0.02, np.clip(sh + veins * 0.4, 0, 1))
        sc_g = np.where(dots, 0.02, np.clip(sh * (1 - veins * 0.88), 0, 1))
        sc_b = np.where(dots, 0.02, np.clip(sh * (1 - veins * 0.9), 0, 1))

        shards = ((np.abs(np.sin(ang * 7 + 0.35)) ** 10) * 0.85
                  + (np.abs(np.cos(ang * 13 - 0.8)) ** 14) * 0.7
                  + (np.abs(np.sin(ang * 23 + rad * 18)) ** 6) * 0.45)
        rim = np.exp(-((rad - (iris_outer - 0.055)) ** 2) / 0.0022) * (0.45 + 0.85 * _hash_noise(ang * 4.5, rad * 20, 1.7))
        white = np.clip((ref_lum > 0.42) * 0.88 + shards * 0.72 + rim * 0.78, 0, 1)
        fib = 0.42 + 0.58 * np.abs(np.sin(ang * 28 + np.sin(rad * 25) * 1.6 + t * 0.15))
        crim = np.clip((0.52 + 0.55 * ref[..., 0] + 0.38 * fib) * (1 + 0.45 * threat), 0, 1)
        ir_r = np.maximum(crim * 0.95, white)
        ir_g = np.clip(white * 0.95 + crim * 0.12, 0, 1)
        ir_b = np.clip(white * 0.96 + crim * 0.14, 0, 1)
        ir_r = np.where(in_limbal, ir_r * 0.22, ir_r)
        ir_g = np.where(in_limbal, ir_g * 0.06, ir_g)
        ir_b = np.where(in_limbal, ir_b * 0.06, ir_b)

        ax, ay = self.ax, self.ay
        glint = np.clip(np.exp(-((ax + 0.18 - yaw * 0.45) ** 2 + (ay + 0.16 - pitch * 0.45) ** 2) / 0.0055)
                        + 0.85 * np.exp(-((ax - 0.24 - yaw * 0.35) ** 2 + (ay - 0.12 - pitch * 0.35) ** 2) / 0.0025), 0, 1)
        eye_r = np.clip(np.where(in_sclera, sc_r, np.where(in_pupil, 0.01, ir_r)) + glint, 0, 1)
        eye_g = np.clip(np.where(in_sclera, sc_g, np.where(in_pupil, 0.01, ir_g)) + glint, 0, 1)
        eye_b = np.clip(np.where(in_sclera, sc_b, np.where(in_pupil, 0.01, ir_b)) + glint, 0, 1)

        # --- lids, skin, lashes -------------------------------------------
        tx = ax * 0.97 + ay * 0.20
        ty = -ax * 0.20 + ay * 0.97
        shift = pitch * 0.32
        arch = np.clip(1 - (tx / 1.46) ** 2, 0, 1) ** 0.7
        up = -lid_open * 0.92 * arch + shift * 0.62
        lo = lid_open * 0.80 * arch + shift * 0.34
        inside = (ty > up) & (ty < lo) & (np.abs(tx) < 1.46)
        shadow = _smoothstep(0, 0.14, ty - up) * _smoothstep(0, 0.06, lo - ty)
        eye_r *= 0.28 + 0.72 * shadow
        eye_g *= 0.16 + 0.84 * shadow
        eye_b *= 0.16 + 0.84 * shadow

        sk = self.sample(0.5 + ax * 0.34, 0.5 + ay * 0.45 + (0.72 - lid_open) * 0.22 * np.sign(ty - (up + lo) * 0.5))
        sn = _hash_noise(ax * 7, ay * 8, 2.4)
        sl = np.clip(0.35 * sk[..., 0] + 0.5 * sk[..., 1] + 0.35 * sn, 0, 1) * self.skin_fade
        sw = sl > 0.62
        sc = (sl > 0.22) & ~sw
        sk_r = np.where(sw, 0.92, np.where(sc, np.clip(sl * 1.15 * (1 + 0.25 * threat), 0.3, 0.85), 0.03))
        sk_g = np.where(sw, 0.88, np.where(sc, sl * 0.16, 0.02))
        sk_b = np.where(sw, 0.90, np.where(sc, sl * 0.18, 0.02))
        sk_r = np.where(self.specks & (sl < 0.1), 0.5, sk_r)

        lu = np.sin(tx * 24 + np.sin(ty * 15) * 2.1) + 0.6 * np.cos(tx * 43 - ty * 10)
        lash_u = (ty <= up + 0.05) & (ty > up - 0.40) & (np.abs(tx) < 1.42) & (lu > 0.28 + (up - ty) * 1.9)
        ll = np.sin(tx * 20 - np.cos(ty * 13) * 1.8) + 0.55 * np.cos(tx * 39 + ty * 9)
        lash_l = (ty >= lo - 0.04) & (ty < lo + 0.32) & (np.abs(tx) < 1.40) & (ll > 0.38 + (ty - lo) * 2.2)
        rimline = (np.abs(ty - up) < 0.048) | (np.abs(ty - lo) < 0.036)
        ink = (lash_u | lash_l | rimline) & (np.abs(tx) < 1.46)

        r = np.where(ink, 0.0, np.where(inside, eye_r, sk_r))
        g = np.where(ink, 0.0, np.where(inside, eye_g, sk_g))
        b = np.where(ink, 0.0, np.where(inside, eye_b, sk_b))

        if self.glitch > 0.05:                       # ink-scratch glitch tear
            grng = np.random.default_rng(int(t * 48))
            for _ in range(int(6 + self.glitch * 16)):
                rr = int(grng.integers(2, self.rows - 2))
                s = int(grng.integers(-16, 17))
                r[rr], g[rr], b[rr] = np.roll(r[rr], s), np.roll(g[rr], s), np.roll(b[rr], s)
                if rr % 3 == 0:
                    r[rr] = np.clip(r[rr] + 0.5 * self.glitch, 0, 1)

        # --- to glyphs + a small palette -------------------------------------
        mx = np.maximum(np.maximum(r, g), b)
        dens = np.clip(mx + self.grain * 0.6, 0, 1)
        vis = dens > 0.10
        self.codes[:] = np.where(vis, RAMP_INK[np.clip((dens * (len(RAMP_INK) - 1)).astype(np.int32), 0, len(RAMP_INK) - 1)], 32)
        chroma = r - np.maximum(g, b)
        red = chroma > 0.3 * mx
        pink = (chroma > 0.1 * mx) & ~red
        red_i = 1 + np.clip((r * 7).astype(np.int32), 0, 6)
        neu_i = 8 + np.clip((mx * 6).astype(np.int32), 0, 5)
        pink_i = 14 + (mx > 0.7)
        lay = np.where(red, red_i, np.where(pink, pink_i, neu_i))
        self.layer[:] = np.where(vis, lay, 0)
        return self.codes, self.layer


def blink_curve(b, close, hold, open_):
    """1 = open, 0 = shut. Returns None once the blink is over."""
    if b < close:
        return 1 - ease(b / close)
    if b < close + hold:
        return 0.0
    if b < close + hold + open_:
        return ease((b - close - hold) / open_)
    return None


class Brain:
    """Blinking, gaze, moods and reactions."""

    def __init__(self):
        now = time.perf_counter()
        self.next_blink = now + random.uniform(1.5, 4.0)
        self.blink = None                 # (start, close, hold, open)
        self.double = False
        self.last_cursor = cursor_pos()
        self.last_move = now
        self.mood_open = 0.0              # eyes slowly open when the wallpaper starts
        self.next_blink = now + random.uniform(3.0, 5.0)
        self.brow = [0.0, 0.0]
        self.click_times = []
        self.roll_start = -10.0
        self.pending_tear = None
        self.next_tear = now + random.uniform(150, 360)    # the odd stray tear
        self.light = [[-0.66, -0.75, 0.0], [-0.66, -0.75, 0.0]]
        self.smile = 0.0
        self.surprise_until = 0.0
        self.curious_until = 0.0
        self.flinch_until = 0.0
        self.wink = None                  # (start, eye index)
        self.clicks = 0
        self.last_click = 0.0
        self.idle_target = (0.0, 0.0)
        self.next_glance = now + 2.0
        self.micro = (0.0, 0.0)
        self.next_micro = now + 0.5
        self.pupil = 0.3
        self.hover_since = None
        self.sleepy = False

    def start_blink(self, now, close=0.08, hold=0.05, open_=0.17):
        self.blink = (now, close, hold, open_)

    def blink_factor(self, now):
        if self.blink is None:
            if now < self.next_blink:
                return 1.0
            if self.sleepy:
                self.start_blink(now, 0.25, 0.25, 0.45)
            else:
                self.start_blink(now)
        t0, c, h, op = self.blink
        f = blink_curve(now - t0, c, h, op)
        if f is not None:
            return f
        self.blink = None
        if not self.double and random.random() < 0.18:
            self.double = True
            self.next_blink = now + 0.12
        else:
            self.double = False
            self.next_blink = now + (random.uniform(4, 9) if self.sleepy else random.uniform(2.0, 6.0))
        return 1.0

    def on_click(self, now, renderer, cx, cy):
        """React to a click on the desktop at canvas position (cx, cy)."""
        for k, e in enumerate(renderer.eyes):
            if abs(cx - e.cx) < e.ew * 1.05 and abs(cy - e.cy) < e.eh * 1.3:
                # poked in the eye! (and it waters)
                self.pending_tear = k
                self.flinch_until = now + 0.7
                self.start_blink(now, 0.05, 0.35, 0.3)
                self.smile = 0.0
                return
        self.click_times = [c for c in self.click_times if now - c < 2.5] + [now]
        if len(self.click_times) >= 5:                   # spam-clicking -> eye roll
            self.click_times = []
            self.roll_start = now
            return
        double = now - self.last_click < 0.4
        self.last_click = now
        self.clicks += 1
        if double or self.clicks % 4 == 0:
            far = 0 if cx > renderer.width / 2 else 1
            self.wink = (now, far)
        else:
            self.curious_until = now + 0.8

    def update(self, now, dt, renderer, screen_x, screen_y, width, click=False):
        cur = cursor_pos()
        moving = cur != self.last_cursor
        if moving:
            if now - self.last_move > SLEEP_AFTER:          # waking up!
                self.surprise_until = now + 0.9
                self.next_blink = now + 0.35
            self.last_cursor = cur
            self.last_move = now
        idle = now - self.last_move
        self.sleepy = idle > SLEEP_AFTER
        local = (cur[0] - screen_x, cur[1] - screen_y)
        if click:
            self.on_click(now, renderer, *local)

        # --- smile when the cursor rests between the eyes --------------------
        e0 = renderer.eyes[0]
        between = (abs(local[0] - renderer.width / 2) < renderer.gap * 0.6
                   and abs(local[1] - e0.cy) < e0.eh * 3)
        if between and not moving:
            self.hover_since = self.hover_since or now
        elif moving or not between:
            self.hover_since = None
        winking = self.wink is not None
        want_smile = 0.0
        if self.hover_since and now - self.hover_since > SMILE_HOVER and not self.sleepy:
            want_smile = 0.8
        if winking:
            want_smile = 0.55
        if now < self.flinch_until:
            want_smile = 0.0
        self.smile += (want_smile - self.smile) * (1 - math.exp(-dt * 6))
        for e in renderer.eyes:
            e.smile = self.smile

        # --- openness and brows ---------------------------------------------
        target_open, target_brow = 1.0, 0.0
        if self.sleepy:
            target_open = 0.42 + 0.05 * math.sin(now * 0.7)
            target_brow = -0.15
        if now < self.curious_until:
            target_open, target_brow = 1.08, 0.7
        if now < self.surprise_until:
            target_open, target_brow = 1.12, 1.0
        if now < self.flinch_until:
            target_brow = -0.6
        rolling = now - self.roll_start < 1.2
        if rolling:
            target_open, target_brow = 0.8, (0.5 if now - self.roll_start < 0.7 else -0.3)
        target_open *= 1 - 0.22 * self.smile
        fast = now < self.surprise_until or now < self.curious_until
        self.mood_open += (target_open - self.mood_open) * (1 - math.exp(-dt * (10 if fast else 2.5)))
        bk = 1 - math.exp(-dt * 8)
        for k in range(2):
            tb = target_brow + 0.25 * self.smile
            if winking:
                tb = -0.45 if k == self.wink[1] else 0.8
            self.brow[k] += (tb - self.brow[k]) * bk

        # --- gaze --------------------------------------------------------------
        if idle > 6 and now > self.next_glance:
            self.idle_target = (random.uniform(-0.6, 0.6), random.uniform(-0.35, 0.3))
            self.next_glance = now + random.uniform(1.2, 3.5)
        if now > self.next_micro:          # tiny fixational jumps
            self.micro = (random.gauss(0, 0.035), random.gauss(0, 0.03))
            self.next_micro = now + random.uniform(0.35, 1.3)

        closeness = 0.0
        for k, e in enumerate(renderer.eyes):
            ex, ey = screen_x + e.cx, screen_y + e.cy
            dx, dy = cur[0] - ex, cur[1] - ey
            dist = math.hypot(dx, dy) or 1.0
            m = dist / (dist + width * 0.22)
            nx, ny = dx / dist * m, dy / dist * m
            if idle > 6:
                nx, ny = self.idle_target
            if rolling:                                   # sweep left -> up -> right
                q = min(1.0, (now - self.roll_start) / 0.9)
                nx, ny = -math.cos(math.pi * q) * 0.75, -math.sin(math.pi * q) * 0.75
            nx += self.micro[0]
            ny += self.micro[1]
            tx, ty = nx * e.ew * 0.5, ny * e.eh * 0.55
            s = 1 - math.exp(-dt * GAZE_SPEED)
            e.gx += (tx - e.gx) * s
            e.gy += (ty - e.gy) * s
            closeness = max(closeness, math.exp(-dist / (width * 0.18)))
            # direction of the cursor "light" as seen from this eye
            lit = 0.0 if idle > 6 else 1.0
            lg = self.light[k]
            lk = 1 - math.exp(-dt * 8)
            lg[0] += (dx / dist - lg[0]) * lk
            lg[1] += (dy / dist - lg[1]) * lk
            lg[2] += (lit - lg[2]) * (1 - math.exp(-dt * 2))

        # --- pupils ------------------------------------------------------------
        target_pupil = 0.29 + 0.1 * closeness + 0.012 * math.sin(now * 0.9)
        if self.sleepy:
            target_pupil += 0.06
        if now < self.curious_until:
            target_pupil += 0.06
        if now < self.flinch_until:
            target_pupil = 0.2
        self.pupil += (target_pupil - self.pupil) * (1 - math.exp(-dt * 5))

        # --- final per-eye openness -------------------------------------------
        o = self.mood_open * self.blink_factor(now)
        opens = [o, o]
        if winking:
            f = blink_curve(now - self.wink[0], 0.1, 0.22, 0.22)
            if f is None:
                self.wink = None
            else:
                opens[self.wink[1]] *= f
        tear = self.pending_tear
        self.pending_tear = None
        if now > self.next_tear:
            tear = random.randrange(2)
            self.next_tear = now + random.uniform(150, 360)
        return {"open": [max(0.0, min(v, 1.12)) for v in opens], "pupil": self.pupil,
                "brow": list(self.brow), "time": now, "dt": dt,
                "cursor": local, "moving": moving, "tear": tear, "click": click,
                "light": [tuple(v) for v in self.light]}


# --------------------------------------------------------------------- app --
FROZEN = getattr(sys, "frozen", False)          # running as a packaged .exe
SETTINGS_DIR = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "AsciiEyes")
THEME_FILE = os.path.join(SETTINGS_DIR, "theme.txt")


def message_box(text, flags=0x40):
    """Small Windows dialog (the .exe has no console to print to)."""
    return user32.MessageBoxW(None, text, "ASCII Eyes", flags)


def load_theme():
    try:
        with open(THEME_FILE, encoding="utf-8") as f:
            name = f.read().strip().lower()
        return name if name in THEME_ORDER or name in GPU_THEMES else GPU_THEME_ORDER[0]
    except OSError:
        return GPU_THEME_ORDER[0] if USE_GPU else THEME


def save_theme(name):
    try:
        os.makedirs(SETTINGS_DIR, exist_ok=True)
        with open(THEME_FILE, "w", encoding="utf-8") as f:
            f.write(name)
    except OSError:
        pass


# ------------------------------------------------------------ fast drawing --
# Each (colour, character) pair is pre-rendered once into a small pixel tile;
# a frame is then just numpy copying tiles into a bitmap that GDI blits to the
# window. Much faster than asking a GUI toolkit to lay out thousands of strings.
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
winmm = ctypes.WinDLL("winmm")

WNDPROC = ctypes.WINFUNCTYPE(LONG_PTR, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)


class WNDCLASSW(ctypes.Structure):
    _fields_ = [("style", wt.UINT), ("lpfnWndProc", WNDPROC), ("cbClsExtra", ctypes.c_int),
                ("cbWndExtra", ctypes.c_int), ("hInstance", wt.HINSTANCE), ("hIcon", wt.HICON),
                ("hCursor", wt.HANDLE), ("hbrBackground", wt.HBRUSH), ("lpszMenuName", wt.LPCWSTR),
                ("lpszClassName", wt.LPCWSTR)]


class BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [("biSize", wt.DWORD), ("biWidth", ctypes.c_long), ("biHeight", ctypes.c_long),
                ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
                ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", ctypes.c_long),
                ("biYPelsPerMeter", ctypes.c_long), ("biClrUsed", wt.DWORD), ("biClrImportant", wt.DWORD)]


class TEXTMETRICW(ctypes.Structure):
    _fields_ = [("tmHeight", ctypes.c_long), ("tmAscent", ctypes.c_long), ("tmDescent", ctypes.c_long),
                ("tmInternalLeading", ctypes.c_long), ("tmExternalLeading", ctypes.c_long),
                ("tmAveCharWidth", ctypes.c_long), ("tmMaxCharWidth", ctypes.c_long),
                ("tmWeight", ctypes.c_long), ("tmOverhang", ctypes.c_long),
                ("tmDigitizedAspectX", ctypes.c_long), ("tmDigitizedAspectY", ctypes.c_long),
                ("tmFirstChar", wt.WCHAR), ("tmLastChar", wt.WCHAR), ("tmDefaultChar", wt.WCHAR),
                ("tmBreakChar", wt.WCHAR), ("tmItalic", ctypes.c_byte), ("tmUnderlined", ctypes.c_byte),
                ("tmStruckOut", ctypes.c_byte), ("tmPitchAndFamily", ctypes.c_byte), ("tmCharSet", ctypes.c_byte)]


class PAINTSTRUCT(ctypes.Structure):
    _fields_ = [("hdc", wt.HDC), ("fErase", wt.BOOL), ("rcPaint", wt.RECT), ("fRestore", wt.BOOL),
                ("fIncUpdate", wt.BOOL), ("rgbReserved", ctypes.c_byte * 32)]


user32.DefWindowProcW.restype = LONG_PTR
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.RegisterClassW.argtypes = [ctypes.POINTER(WNDCLASSW)]
user32.CreateWindowExW.restype = wt.HWND
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD, ctypes.c_int, ctypes.c_int,
                                   ctypes.c_int, ctypes.c_int, wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.DestroyWindow.argtypes = [wt.HWND]
user32.PeekMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT, wt.UINT]
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.GetDC.restype = wt.HDC
user32.GetDC.argtypes = [wt.HWND]
user32.ReleaseDC.argtypes = [wt.HWND, wt.HDC]
user32.BeginPaint.restype = wt.HDC
user32.BeginPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.EndPaint.argtypes = [wt.HWND, ctypes.POINTER(PAINTSTRUCT)]
user32.AdjustWindowRectEx.argtypes = [ctypes.POINTER(wt.RECT), wt.DWORD, wt.BOOL, wt.DWORD]
user32.ClientToScreen.argtypes = [wt.HWND, ctypes.POINTER(wt.POINT)]
user32.LoadCursorW.restype = wt.HANDLE
user32.LoadCursorW.argtypes = [wt.HINSTANCE, ctypes.c_void_p]
kernel32.GetModuleHandleW.restype = wt.HMODULE
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
gdi32.CreateCompatibleDC.restype = wt.HDC
gdi32.CreateCompatibleDC.argtypes = [wt.HDC]
gdi32.DeleteDC.argtypes = [wt.HDC]
gdi32.CreateDIBSection.restype = wt.HBITMAP
gdi32.CreateDIBSection.argtypes = [wt.HDC, ctypes.c_void_p, wt.UINT, ctypes.POINTER(ctypes.c_void_p),
                                   wt.HANDLE, wt.DWORD]
gdi32.SelectObject.restype = wt.HGDIOBJ
gdi32.SelectObject.argtypes = [wt.HDC, wt.HGDIOBJ]
gdi32.DeleteObject.argtypes = [wt.HGDIOBJ]
gdi32.CreateFontW.restype = wt.HFONT
gdi32.CreateFontW.argtypes = [ctypes.c_int] * 5 + [wt.DWORD] * 8 + [wt.LPCWSTR]
gdi32.GetTextMetricsW.argtypes = [wt.HDC, ctypes.POINTER(TEXTMETRICW)]
gdi32.GetDeviceCaps.argtypes = [wt.HDC, ctypes.c_int]
gdi32.SetTextColor.argtypes = [wt.HDC, wt.DWORD]
gdi32.SetBkMode.argtypes = [wt.HDC, ctypes.c_int]
gdi32.TextOutW.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, wt.LPCWSTR, ctypes.c_int]
gdi32.BitBlt.argtypes = [wt.HDC, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                         wt.HDC, ctypes.c_int, ctypes.c_int, wt.DWORD]

WM_DESTROY, WM_CLOSE, WM_PAINT, WM_ERASEBKGND = 0x2, 0x10, 0xF, 0x14
SRCCOPY = 0x00CC0020
WS_OVERLAPPEDWINDOW, WS_VISIBLE = 0x00CF0000, 0x10000000
GLYPHS = 96                              # printable ASCII 32..127


class DIB:
    """A top-down 32-bit bitmap selected into a memory DC, viewable as numpy."""

    def __init__(self, w, h):
        self.w, self.h = w, h
        bi = BITMAPINFOHEADER(ctypes.sizeof(BITMAPINFOHEADER), w, -h, 1, 32, 0, 0, 0, 0, 0, 0)
        bits = ctypes.c_void_p()
        screen = user32.GetDC(None)
        self.dc = gdi32.CreateCompatibleDC(screen)
        self.bmp = gdi32.CreateDIBSection(screen, ctypes.byref(bi), 0, ctypes.byref(bits), None, 0)
        user32.ReleaseDC(None, screen)
        gdi32.SelectObject(self.dc, self.bmp)
        self.px = np.ctypeslib.as_array(ctypes.cast(bits, ctypes.POINTER(ctypes.c_uint8)), shape=(h, w, 4))

    def close(self):
        gdi32.DeleteDC(self.dc)
        gdi32.DeleteObject(self.bmp)


def hex_bgra(c):
    c = c.lstrip("#")
    return np.array([int(c[4:6], 16), int(c[2:4], 16), int(c[0:2], 16), 255], np.float32)


def make_glyphs():
    """Render ASCII 32..127 in the wallpaper font. Returns (masks, cell w, cell h)."""
    screen = user32.GetDC(None)
    dpi = gdi32.GetDeviceCaps(screen, 90) or 96          # LOGPIXELSY
    user32.ReleaseDC(None, screen)
    font = gdi32.CreateFontW(-round(FONT_SIZE * dpi / 72), 0, 0, 0, 400, 0, 0, 0,
                             1, 0, 0, 4, 0x31, FONT_FAMILY)   # ANTIALIASED_QUALITY, FIXED|MODERN
    probe = DIB(8, 8)
    old = gdi32.SelectObject(probe.dc, font)
    tm = TEXTMETRICW()
    gdi32.GetTextMetricsW(probe.dc, ctypes.byref(tm))
    gdi32.SelectObject(probe.dc, old)
    probe.close()
    cw, ch = max(1, tm.tmAveCharWidth), max(1, tm.tmHeight + tm.tmExternalLeading)
    sheet = DIB(cw * GLYPHS, ch)
    sheet.px[:] = 0
    gdi32.SelectObject(sheet.dc, font)
    gdi32.SetBkMode(sheet.dc, 1)                          # TRANSPARENT
    gdi32.SetTextColor(sheet.dc, 0xFFFFFF)
    for i in range(GLYPHS):
        gdi32.TextOutW(sheet.dc, i * cw, 0, chr(32 + i), 1)
    masks = sheet.px[:, :, 1].astype(np.float32) / 255.0  # green channel = coverage
    masks = masks.reshape(ch, GLYPHS, cw).transpose(1, 0, 2).copy()
    sheet.close()
    gdi32.DeleteObject(font)
    return masks, cw, ch


# ------------------------------------------------------------- GPU eye --
# The default look: one huge 3D eyeball drawn by a fragment shader on the
# graphics card. Every character cell is computed in parallel (iris fibres,
# pupil, veined sclera, lids, speckled skin), then stamped with a glyph from a
# font atlas -- so it stays smooth at 60 fps with tiny characters, and the CPU
# barely does anything. Uses Windows' built-in OpenGL; falls back to the CPU
# renderer if OpenGL isn't available.
GPU_FPS = 0                  # 0 = match the monitor's refresh rate (e.g. 144)
CANTHAL_TILT = 0.14          # how much higher the outer corner sits (0 = level)
GAZE_SPEED = 40.0            # how fast the eye snaps to the cursor (higher = faster)
EDIT_SHAPE = True            # drag the eye's corners and lids to reshape it; right-click resets
HUNTER_EYES = True           # narrow hooded eye under a low, heavy brow
VIGNETTE = 0.9               # darkening towards the screen edges (0 = off, 1 = strong)
GPU_FONT_SIZE = 7            # points; smaller = finer, more photographic
GPU_RAMP = " .'`:;!ilvxzcoaXZO0Q#%&@"

def _rgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))

# pupil: 0 round, 1 star, 2 slit;  prism: how much the iris cycles colour
GPU_THEMES = {
    "noir":     dict(bg="#020202", skin="#6c6c6c", sclera="#bdbdbd", vein="#505050",
                     deep="#121212", iris="#8c8c8c", hi="#f4f4f4", glint="#ffffff", pupil=1, prism=0.0, mono=1),
    "amethyst": dict(bg="#07040a", skin="#6e5a7a", sclera="#9a94a6", vein="#4a4252",
                     deep="#24102f", iris="#7a4f9e", hi="#d2b4f0", glint="#ffffff", pupil=1, prism=0.0),
    "crimson":  dict(bg="#050203", skin="#7a2a30", sclera="#c4b8ba", vein="#8a1420",
                     deep="#30030a", iris="#b8141f", hi="#ffb8b0", glint="#fff4f0", pupil=2, prism=0.0),
    "azure":    dict(bg="#03060a", skin="#4a5a6e", sclera="#a2aebc", vein="#56647a",
                     deep="#082440", iris="#3a8ac8", hi="#c8f0ff", glint="#ffffff", pupil=0, prism=0.0),
    "tawny":    dict(bg="#070402", skin="#7a5530", sclera="#b4a88e", vein="#6a5a40",
                     deep="#3e2004", iris="#c07e1c", hi="#ffe0a0", glint="#fff8e6", pupil=0, prism=0.0),
    "prism":    dict(bg="#04050a", skin="#3a4258", sclera="#9aa4bc", vein="#4a5470",
                     deep="#101828", iris="#8090c0", hi="#ffffff", glint="#ffffff", pupil=1, prism=1.0),
}
GPU_THEME_ORDER = list(GPU_THEMES)
TO_GPU_THEME = {"carmine": "crimson"}           # old CPU theme names -> GPU ones
TO_CPU_THEME = {"amethyst": "azure", "noir": "azure"}

# --- scrolling code window ---------------------------------------------------
CODE_POSITIONS = ["Off", "Left", "Right", "Middle", "Everywhere"]
CODE_TEX_W = 256                                 # characters per line kept
_CODE_KEYWORDS = set("""def class return if elif else for while in not and or is import from as try
except finally with lambda yield None True False pass break continue global raise self float vec2
vec3 vec4 int bool uniform void const sampler2D""".split())
_CODE_TOKEN = re.compile(r"(#.*$|//.*$)|(\"[^\"]*\"|'[^']*')|(\b\d+\.?\d*\b)|([A-Za-z_]\w*)")


def code_source():
    """The program's own source (bundled into the .exe), else the shader."""
    for path in (os.path.join(getattr(sys, "_MEIPASS", ""), "ascii_eyes.py"), os.path.abspath(__file__)):
        try:
            with open(path, encoding="utf-8") as f:
                return f.read()
        except OSError:
            pass
    return FRAG_SHADER


def code_texture():
    """Rows of (character, colour class) bytes; row 0 is the window title."""
    lines = [ln.replace("\t", "    ").rstrip() for ln in code_source().splitlines()] or [""]
    arr = np.zeros((len(lines) + 1, CODE_TEX_W, 2), np.uint8)
    arr[:, :, 0] = 32
    title = "ascii_eyes.py"
    arr[0, :len(title), 0] = np.frombuffer(title.encode(), np.uint8)
    for y, ln in enumerate(lines, 1):
        ln = ln[:CODE_TEX_W - 1]
        raw = np.frombuffer(ln.encode("ascii", "replace"), np.uint8)
        arr[y, :len(raw), 0] = raw
        arr[y, CODE_TEX_W - 1, 0] = len(raw)      # last column: the line's length (for typing)
        for m in _CODE_TOKEN.finditer(ln):       # tiny syntax highlighter
            if m.group(1):
                cls = 2
            elif m.group(2):
                cls = 3
            elif m.group(3):
                cls = 4
            elif m.group(4) in _CODE_KEYWORDS:
                cls = 1
            else:
                continue
            arr[y, m.start():m.end(), 1] = cls * 50
    return np.ascontiguousarray(arr)


# --- user settings (edited from the + button's settings window) -------------
COLOR_KEYS = [("bg", "Background"), ("skin", "Skin and brow"), ("sclera", "Eye white"),
              ("vein", "Veins"), ("iris", "Iris"), ("deep", "Iris shadow"),
              ("hi", "Highlights"), ("glint", "Glint")]
PUPILS = ["Theme default", "Round", "Star", "Slit"]


def default_settings():
    return {"colors": {}, "mono": None, "pupil": None, "vignette": VIGNETTE, "eye_scale": 1.0,
            "gaze_speed": GAZE_SPEED, "fps": GPU_FPS, "hunter": HUNTER_EYES, "show_plus": True,
            "shape_reset": 0, "code_window": "Off", "code_speed": 3.0}


def settings_file():
    return os.path.join(SETTINGS_DIR, "settings.json")


def load_settings():
    st = default_settings()
    try:
        with open(settings_file(), encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            for k in st:
                if k in saved:
                    st[k] = saved[k]
    except (OSError, ValueError):
        pass
    if not isinstance(st["colors"], dict):
        st["colors"] = {}
    return st


def save_settings(st):
    try:
        os.makedirs(SETTINGS_DIR, exist_ok=True)
        tmp = settings_file() + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(st, f, indent=1)
        os.replace(tmp, settings_file())
    except OSError:
        pass


def effective_theme(name, st=None):
    """A GPU theme with the user's colour / pupil / black-and-white overrides."""
    t = dict(GPU_THEMES.get(name, GPU_THEMES[GPU_THEME_ORDER[0]]))
    if st:
        for k, v in st.get("colors", {}).items():
            if k in t and isinstance(v, str) and len(v.lstrip("#")) == 6:
                t[k] = v
        if st.get("mono") is not None:
            t["mono"] = int(bool(st["mono"]))
        if st.get("pupil") is not None:
            t["pupil"] = int(st["pupil"])
    return t

FRAG_SHADER = r"""
#version 120
uniform vec2 uRes, uCell, uGaze, uLight, uCornerI, uCornerO;
uniform vec4 uLid;   // upper height, lower height, upper peak, lower peak
uniform vec4 uPlus;  // settings button: centre x, y (pixels), radius, hover
uniform vec4 uCodeRect;          // code window, pixels (x0, y0, x1, y1), y down
uniform vec2 uCodeSize;          // code texture: characters per line, lines
uniform float uCodeMode, uCodeSpeed;   // 0 off 1 left 2 right 3 middle 4 everywhere; lines/s
uniform sampler2D uAscii, uCode, uCells;
uniform vec2 uGrid;               // character cells across, down (pass 2)
uniform float uScale, uTime, uOpen, uPupil, uGlitch, uGlyphs, uPupilShape, uPrism, uLit, uTilt, uMono, uVig, uHunter;
uniform sampler2D uAtlas;
uniform vec3 cBg, cSkin, cSclera, cVein, cDeep, cIris, cHi, cGlint;

float sq(float x) { return x * x; }
float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float noise(vec2 p) {
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
}
float fbm(vec2 p) {
    float s = 0.0, a = 0.5;
    for (int k = 0; k < 4; k++) { s += a * noise(p); p = p * 2.03 + 17.0; a *= 0.5; }
    return s;
}
vec3 hue(float h) { return clamp(abs(mod(h * 6.0 + vec3(0.0, 4.0, 2.0), 6.0) - 3.0) - 1.0, 0.0, 1.0); }

vec3 eyeball(vec2 p, vec2 lp, float up, float lo, float ax, float W, float h) {
    // --- eyeball: a sphere bigger than the opening, so the white reaches the
    //     corners, turned towards the gaze ---------------------------------------
    float R = 1.95;
    vec2 ps = p / R;
    float z = sqrt(max(0.0, 1.0 - dot(ps, ps)));
    vec3 n = vec3(ps, z);
    float cy = cos(uGaze.x), sy = sin(uGaze.x), cp = cos(uGaze.y), sp2 = sin(uGaze.y);
    float x1 = n.x * cy - n.z * sy;
    float z1 = n.x * sy + n.z * cy;
    float y2 = n.y * cp - z1 * sp2;
    float z2 = n.y * sp2 + z1 * cp;
    float irisR = mix(0.355, 0.28, h);
    vec2 q = vec2(x1, y2) / irisR;
    float rr = length(q);
    float th = atan(q.y, q.x);
    vec2 an = vec2(cos(th), sin(th));
    vec2 sl = vec2(x1, y2);

    // sclera: wet porcelain, faint wavy bands, branching capillaries
    float band = smoothstep(0.80, 1.0, abs(sin((y2 + 0.07 * abs(sin(x1 * 18.0))) * 11.0 + fbm(sl * 5.6) * 2.0)));
    float blot = fbm(sl * 7.0 + 3.0);
    float grain = noise(sl * 60.0);
    vec3 sclera = cSclera * (0.50 + 0.45 * z) * (0.72 + 0.45 * blot) * (0.9 + 0.2 * grain);
    sclera = mix(sclera, cVein * (0.5 + 0.5 * z), band * 0.45);
    float rn = 1.0 - abs(2.0 * fbm(sl * 9.0 + 11.0) - 1.0);
    float rn2 = 1.0 - abs(2.0 * noise(sl * 26.0 + 4.0) - 1.0);
    float vein = (pow(rn, 9.0) + 0.7 * pow(rn2, 12.0)) * smoothstep(1.08, 1.9, rr) * (0.55 + 0.45 * ax);
    vec3 veinCol = cVein * vec3(1.5, 0.75, 0.8) + vec3(0.16, 0.0, 0.03);
    sclera = mix(sclera, veinCol, clamp(vein * 1.2, 0.0, 0.9));
    // caruncle: the pink fold in the inner corner
    vec2 cq = (lp - vec2(-W * 0.92, (up + lo) * 0.5 + 0.02)) / vec2(0.11, 0.085);
    float car = exp(-dot(cq, cq));
    sclera = mix(sclera, vec3(0.80, 0.45, 0.52) * (0.55 + 0.6 * cSclera.r), car * 0.85);

    // iris: radial fibres, crypts, bright rays, collarette, dark rim
    float pr = uPupil;
    float rot = uTime * 0.06;
    float pshape = pr;
    if (uPupilShape > 0.5 && uPupilShape < 1.5) {        // star
        float c5 = 0.5 + 0.5 * cos(5.0 * (th - rot));
        pshape = pr * mix(0.60, 1.08, pow(c5, 1.6));
    }
    float pupilD = rr - pshape;
    if (uPupilShape > 1.5) pupilD = length(q / vec2(0.32, 1.0)) - pr * 1.05;   // slit
    float s1 = fbm(an * 5.0 + vec2(rr * 0.9, -rr * 0.5));
    float s2 = noise(an * 34.0 + vec2(rr * 0.6, 0.0));
    float s3 = noise(an * 70.0 + vec2(0.0, rr * 0.4));
    float streak = 0.45 * s1 + 0.35 * s2 + 0.20 * s3;
    float crypt = smoothstep(0.62, 0.78, fbm(q * 3.5 + 5.0)) * smoothstep(0.35, 0.8, rr);
    streak = clamp(streak - crypt * 0.35, 0.0, 1.0);
    float rays = pow(clamp(streak * 1.45 - 0.25, 0.0, 1.0), 1.8);
    float coll = exp(-sq((rr - (pr * 1.55 + 0.06 * s2)) / 0.07));
    vec3 irisCol = mix(cDeep, cIris * 1.25, smoothstep(0.25, 0.8, streak));
    irisCol += cHi * (rays * 0.65 + coll * 0.4);
    irisCol *= 0.6 + 0.4 * smoothstep(1.0, 0.5, rr);
    if (uPrism > 0.0) irisCol = mix(irisCol, hue(th / 6.2832 + rr * 0.3 + uTime * 0.05) * (0.25 + 0.9 * streak), uPrism * 0.75);
    float limbal = smoothstep(0.86, 0.96, rr) * (1.0 - smoothstep(1.02, 1.12, rr));
    vec3 eye = (rr < 1.0) ? irisCol : sclera;
    eye *= 1.0 - limbal * 0.95;
    float pupil = 1.0 - smoothstep(-0.015, 0.02, pupilD);
    eye = mix(eye, vec3(0.012), pupil * step(rr, 1.0));
    eye *= step(0.0, z2);

    // wet highlights: a reflected window that follows the cursor light, a hot
    // spot by the pupil, and a glossy waterline along the lower lid
    vec2 wq = (p - (vec2(-0.42, -0.26) + uLight * 0.14)) / vec2(0.17, 0.11);
    float win = (1.0 - smoothstep(0.75, 1.0, max(abs(wq.x), abs(wq.y))))
              * smoothstep(0.06, 0.12, abs(wq.x)) * smoothstep(0.08, 0.15, abs(wq.y));
    vec2 gq = vec2(0.16, -0.20) + uLight * 0.05;
    float spot = exp(-dot(q - gq, q - gq) / 0.006) * step(rr, 1.0);
    float water = exp(-sq((lo - lp.y - 0.03) / 0.012)) * smoothstep(1.0, 0.6, ax);
    eye += cGlint * (win * 0.38 * uLit + spot * 0.9 + water * 0.3);

    // lid shadow and soft corners
    float lidSh = smoothstep(0.0, mix(0.30, 0.16, h), lp.y - up) * (0.6 + 0.4 * smoothstep(0.0, 0.10, lo - lp.y));
    eye *= mix(0.25, 0.42, h) + mix(0.75, 0.58, h) * lidSh;
    eye *= 1.0 - 0.45 * smoothstep(0.82, 1.0, ax);
    return eye;
}

// Hunter eyes: a deep-set almond under a low, heavy brow. Here the skin around
// the eye is lit (a fine pore texture), so the brow, lash line and lashes can
// be dark hair against it -- the way they read in a photo.
vec3 shadeHunter(vec2 p0, vec2 cell) {
    vec2 p = p0 - vec2(0.0, 0.10);                   // face frame (brow, skin)
    // the opening is defined by two draggable corners and two lid handles
    vec2 cc = 0.5 * (uCornerI + uCornerO);
    float W = max(0.2, 0.5 * (uCornerO.x - uCornerI.x));
    float sl = (uCornerO.y - uCornerI.y) / (2.0 * W); // corner slope = canthal tilt
    vec2 dq = p0 - cc;
    vec2 lp = vec2(dq.x, dq.y - sl * dq.x);          // lid frame: corners on lp.y = 0
    float t = lp.x / W;                              // -1 inner corner .. +1 outer corner
    float axr = abs(t);
    float ax = min(axr, 1.0);
    float o = uOpen;
    float oc = clamp(o, 0.0, 1.0);

    // almond opening: the upper lid runs flat, then drops in a long slope to a
    // pointed inner corner; the lower lid is a shallow curve, deepest just
    // inside the centre
    // each lid's highest point can slide along the eye (uLid.z / uLid.w)
    float tu = clamp((t - uLid.z) / (t < uLid.z ? 1.0 + uLid.z : 1.0 - uLid.z), -1.0, 1.0);
    float au = abs(tu);
    float fu = (tu < 0.0) ? pow(max(0.0, 1.0 - pow(au, 1.6)), 1.45)
                          : pow(max(0.0, 1.0 - pow(au, 2.2)), 1.35);
    float tl = clamp((t - uLid.w) / (t < uLid.w ? 1.0 + uLid.w : 1.0 - uLid.w), -1.0, 1.0);
    float fl = pow(max(0.0, 1.0 - tl * tl), 1.35);
    float up = -o * uLid.x * fu + uGaze.y * 0.08 * o;
    float lo = o * uLid.y * fl + uGaze.y * 0.06 * o;
    float inside = smoothstep(0.0, 0.012, lp.y - up) * smoothstep(0.0, 0.012, lo - lp.y) * step(axr, 0.999);

    // --- lit skin ---------------------------------------------------------------
    vec2 fp = p / vec2(2.6, 1.25);
    float face = smoothstep(1.25, 0.25, length(fp)) * (0.75 + 0.25 * fbm(p * 1.3 + 7.0));
    float pores = 0.72 + 0.28 * noise(p * 38.0) + 0.45 * (fbm(p * 5.0) - 0.5);
    vec2 bp = vec2(p.x, p.y + 0.05 * p.x);           // brow follows the tilt only slightly
    float tb = bp.x / W;
    float browY = -0.47 - 0.05 * exp(-sq((tb - 0.45) / 0.5)) + 0.04 * smoothstep(0.85, 1.25, tb)
                + 0.17 * sq(smoothstep(0.1, -1.1, tb))
                // the brow rides up when the lid is opened wider or the eye is moved up
                + min(0.0, cc.y - 0.12) - 1.05 * max(0.0, uLid.x - 0.31);
    float thick = mix(0.27, 0.10, smoothstep(-0.9, 1.2, tb));
    float light = 1.0;
    // brow bone catches the light; the hood under the brow falls into shadow
    light += 0.45 * exp(-sq((bp.y - (browY - thick * 0.5 - 0.10)) / 0.10)) * smoothstep(1.4, 0.4, abs(tb - 0.1));
    float hood = smoothstep(browY + thick * 0.4, up - 0.005, lp.y) * step(lp.y, up) * (1.0 - smoothstep(0.95, 1.15, axr));
    light *= 1.0 - 0.72 * hood;
    // shadowed socket by the nose, soft shadow under the eye, cheek highlight
    light *= 1.0 - 0.55 * exp(-sq((t + 1.18) / 0.22)) * exp(-sq((lp.y + 0.05) / 0.45));
    light *= 1.0 - 0.38 * exp(-sq((lp.y - (lo + 0.13)) / 0.09)) * smoothstep(1.15, 0.2, axr);
    light += 0.25 * exp(-sq((lp.y - (lo + 0.42)) / 0.16)) * smoothstep(1.3, 0.2, abs(t - 0.2));
    vec3 skin = cSkin * 0.42 * face * pores * light;

    // --- brow: thick blunt head, tapering tail, dark hairs over the skin ------
    float bd = (bp.y - browY) / thick;
    float browMask = (1.0 - smoothstep(0.30, 0.55, abs(bd)))
                   * smoothstep(-1.10, -0.97, tb) * (1.0 - smoothstep(1.12, 1.28, tb));
    float ang = mix(1.30, 0.20, smoothstep(-0.98, -0.55, tb));   // head hairs stand up, body sweeps out
    vec2 dir = vec2(cos(ang), -sin(ang));
    vec2 perp = vec2(-dir.y, dir.x);
    vec2 hq = vec2(dot(bp, dir) * 4.0, dot(bp, perp) * 46.0);
    float hair = smoothstep(0.22, 0.70, 0.65 * noise(hq) + 0.35 * noise(hq * 2.3 + 5.0));
    float brow = browMask * mix(0.62, 1.0, hair) * (1.0 - 0.45 * smoothstep(0.2, 0.5, abs(bd)));
    skin = mix(skin, cSkin * (0.75 + 1.4 * hair) * (0.6 + 0.4 * face), clamp(brow * 1.3, 0.0, 1.0));

    // --- lashes: short dark strands, longest at the outer corner ---------------
    float lash = 0.0;
    float du = up - lp.y;
    if (du > 0.0 && du < 0.2 && axr < 0.98) {
        float outer = smoothstep(-0.5, 1.0, t);
        float xs = lp.x - du * du * (1.5 + 3.0 * outer);
        float id = floor(xs * 34.0);
        float f = fract(xs * 34.0);
        float len = (0.04 + 0.10 * outer) * (0.6 + 0.5 * hash(vec2(id, 7.0))) * (0.4 + 0.6 * oc);
        lash = (1.0 - smoothstep(0.08, 0.22, abs(f - 0.5))) * step(du, len) * max(0.0, 1.0 - du / max(len, 0.001));
    }
    float dd = lp.y - lo;
    if (dd > 0.0 && dd < 0.12 && axr < 0.95) {
        float outer = smoothstep(-0.3, 1.0, t);
        float xs = lp.x - dd * dd * 2.5 * (0.3 + outer);
        float id = floor(xs * 26.0);
        float f = fract(xs * 26.0);
        float len = (0.025 + 0.06 * outer) * (0.5 + 0.6 * hash(vec2(id, 3.0))) * oc;
        lash = max(lash, 0.8 * (1.0 - smoothstep(0.08, 0.22, abs(f - 0.5))) * step(dd, len) * max(0.0, 1.0 - dd / max(len, 0.001)));
    }
    skin = mix(skin, cSkin * 1.6 + cHi * 0.1, clamp(lash, 0.0, 1.0));

    vec3 col = cBg + skin;
    if (inside > 0.0)
        col = mix(col, eyeball(dq, lp, up, lo, ax, W, 1.0), inside);

    // lash lines: a heavy dark upper rim (thicker toward the outer corner) and a
    // thinner lower one, drawn over both skin and eyeball
    float corner = 1.0 - smoothstep(0.93, 1.03, axr);
    float ul = exp(-sq((lp.y - up + 0.006) / (0.024 + 0.014 * smoothstep(-0.4, 1.0, t)))) * corner;
    float ll = exp(-sq((lp.y - lo - 0.006) / 0.014)) * corner * 0.75;
    col *= 1.0 - 0.95 * clamp(ul + ll, 0.0, 1.0);
    return col;
}

vec3 shade(vec2 p, vec2 cell) {
    if (uHunter > 0.5) return shadeHunter(p, cell);
    // --- the opening: a wide oval/almond with a positive canthal tilt --------
    // (sheared so the outer corner -- on the right -- sits higher than the inner)
    float W = 1.72;
    vec2 lp = vec2(p.x, p.y + uTilt * p.x);
    float t = lp.x / W;                              // -1 inner corner .. +1 outer corner
    float axr = abs(t);                              // > 1 beyond the corners
    float ax = min(axr, 1.0);
    float h = uHunter;                               // 1 = hunter eyes
    float arch = pow(max(0.0, 1.0 - ax * ax), t < 0.0 ? 0.50 : 0.66);
    // hunter eyes: a low, nearly straight upper lid (flat-topped arch) that
    // covers the top of the iris, over a gently curved lower lid
    float archU = mix(arch, pow(max(0.0, 1.0 - pow(ax, 2.6)), mix(0.42, 0.30, step(0.0, t))), h);
    float peak = 1.0 + mix(0.12, 0.05, h) * t * (1.0 - ax);
    float o = uOpen;
    float oc = clamp(o, 0.0, 1.0);
    float up = 0.03 - o * mix(0.70, 0.33, h) * archU * peak + uGaze.y * mix(0.20, 0.12, h) * o;
    float lo = 0.03 + o * mix(0.46, 0.47, h) * arch + uGaze.y * 0.10 * o;
    float inside = smoothstep(0.0, 0.025, lp.y - up) * smoothstep(0.0, 0.025, lo - lp.y) * step(ax, 0.999);

    // --- background: slow drifting haze and a few twinkling motes -------------
    float haze = fbm(p * 1.3 + vec2(uTime * 0.02, -uTime * 0.015));
    vec3 col = cBg + cSkin * 0.06 * smoothstep(0.45, 0.8, haze);
    float tw = hash(cell * 1.13 + 0.5);
    if (tw > 0.9965) col += cHi * max(0.0, 0.3 + 0.5 * sin(uTime * (1.0 + tw * 3.0) + tw * 50.0)) * 0.55;

    // --- skin: speckled clusters around the eye, fading into the dark ---------
    vec2 fp = lp / vec2(2.4, 1.45);
    float fall = exp(-dot(fp, fp) * 1.15);
    float sp = fbm(p * 3.2 + 7.0);
    float speck = smoothstep(0.52, 0.72, sp) * step(0.35, hash(cell * 0.37 + 3.1));
    float dl = min(abs(lp.y - up), abs(lp.y - lo));
    float rimDark = (1.0 - smoothstep(0.0, 0.12, dl)) * (1.0 - smoothstep(0.92, 1.0, axr));
    col += cSkin * (speck * 0.8 * fall + 0.06 * fall) * (1.0 - 0.8 * rimDark);

    // eyelid crease above (hidden under the hood for hunter eyes), soft fold below
    float creaseY = up - 0.20 - 0.10 * arch;
    float crease = exp(-sq((lp.y - creaseY) / 0.02)) * smoothstep(1.0, 0.45, axr) * (1.0 - h);
    float underY = lo + 0.17 + 0.04 * arch;
    float under = exp(-sq((lp.y - underY) / 0.022)) * smoothstep(0.9, 0.3, axr);
    col += cSkin * (crease * (0.5 + 0.6 * oc) + under * 0.35);

    if (h > 0.0) {
        // heavy, low, straight brow sitting right over the eye, thick at the
        // head and tapering to a tail that kicks up past the outer corner
        vec2 bp = vec2(p.x, p.y + 0.035 * p.x);          // brows stay almost level
        float tb = bp.x / (W * 1.08);
        float browY = -0.385 - 0.045 * exp(-sq((tb - 0.35) / 0.55)) - 0.025 * max(tb, 0.0);
        float thick = mix(0.21, 0.075, smoothstep(-0.95, 1.15, tb));
        float bd = (bp.y - browY) / thick;               // -0.5..0.5 inside the brow
        float browMask = (1.0 - smoothstep(0.35, 0.55, abs(bd))) * smoothstep(-1.05, -0.88, tb) * (1.0 - smoothstep(1.05, 1.2, tb));
        // hairs: inner ones stand up, the rest sweep outwards
        float ang = mix(1.25, 0.28, smoothstep(-0.9, -0.45, tb));
        vec2 dir = vec2(cos(ang), -sin(ang));
        vec2 perp = vec2(-dir.y, dir.x);
        // streaky noise stretched along the hair direction reads as hair at any row spacing
        vec2 hq = vec2(dot(bp, dir) * 5.0, dot(bp, perp) * 42.0);
        float hair = smoothstep(0.30, 0.78, 0.65 * noise(hq) + 0.35 * noise(hq * 2.1 + 9.0));
        float browVal = browMask * (0.45 + 0.55 * hair) * (0.8 + 0.3 * fbm(bp * 6.0));
        // hooded lid: deep shadow between brow and lash line, brow-bone sheen above
        float hood = smoothstep(browY + thick * 0.5, up - 0.01, bp.y + (lp.y - bp.y) * 0.5) * step(lp.y, up) * (1.0 - smoothstep(0.95, 1.1, axr));
        float bone = exp(-sq((bp.y - (browY - thick * 0.6 - 0.07)) / 0.06)) * smoothstep(1.2, 0.3, abs(tb));
        col *= 1.0 - 0.85 * hood;
        col += cSkin * (bone * 0.22 + hood * 0.05 * fbm(lp * 9.0));
        col = mix(col, cSkin * 1.9 + cHi * 0.12, clamp(browVal, 0.0, 1.0));
    }

    // lashes: curled strands, longest toward the outer corner
    float du = up - lp.y;
    if (du > 0.0 && du < 0.3 && axr < 0.98) {
        float outer = smoothstep(-0.4, 1.0, t);
        float xs = lp.x - du * du * (1.0 + 2.8 * outer);
        float id = floor(xs * 24.0);
        float f = fract(xs * 24.0);
        float len = (0.05 + 0.19 * outer) * (0.6 + 0.5 * hash(vec2(id, 7.0))) * (0.35 + 0.65 * oc);
        float strand = (1.0 - smoothstep(0.05, 0.16, abs(f - 0.5))) * step(du, len) * pow(max(0.0, 1.0 - du / max(len, 0.001)), 0.7);
        col += mix(cSkin * 1.5, cHi, 0.15) * strand * 0.6;
    }
    float dd = lp.y - lo;
    if (dd > 0.0 && dd < 0.16 && axr < 0.95) {
        float outer = smoothstep(-0.2, 1.0, t);
        float xs = lp.x - dd * dd * 2.0 * (0.3 + outer);
        float id = floor(xs * 22.0);
        float f = fract(xs * 22.0);
        float len = (0.03 + mix(0.08, 0.11, h) * outer) * (0.5 + 0.6 * hash(vec2(id, 3.0))) * oc;
        float strand = (1.0 - smoothstep(0.05, 0.16, abs(f - 0.5))) * step(dd, len) * (1.0 - dd / max(len, 0.001));
        col += cSkin * 1.3 * strand * 0.5;
    }
    if (inside <= 0.0) return col;

    vec3 eye = eyeball(p, lp, up, lo, ax, W, h);
    return mix(col, eye, inside);
}


// ---------------------------------------------------------- code window --
float codeGlyph(float code, vec2 lc) {
    if (code < 33.0 || code > 126.0) return 0.0;
    return texture2D(uAscii, vec2((code - 32.0 + lc.x) / 96.0, lc.y)).r;
}

vec2 codeAt(float col, float line) {           // (character, colour class)
    if (col < 0.0 || col >= uCodeSize.x) return vec2(32.0, 0.0);
    vec4 t = texture2D(uCode, vec2((col + 0.5) / uCodeSize.x, (line + 0.5) / uCodeSize.y));
    return vec2(floor(t.r * 255.0 + 0.5), floor(t.a * 255.0 / 50.0 + 0.5));
}

vec3 codeInk(float cls) {
    vec3 c = cSclera * 0.80;                    // plain code
    if (cls == 1.0) c = mix(cIris, cHi, 0.45) * 1.25;   // keywords
    else if (cls == 2.0) c = cVein * 1.2 + 0.06;        // comments
    else if (cls == 3.0) c = cHi * 0.95;                // strings
    else if (cls == 4.0) c = cGlint * 0.85;             // numbers
    if (uMono > 0.5) c = vec3(dot(c, vec3(0.299, 0.587, 0.114)) * 1.08);
    return c;
}

vec3 codeWindow(vec2 fc, vec3 outc) {
    // a frameless terminal: the source is typed out line by line at ~20%
    // opacity over the eye, and scrolls up a line as each one finishes
    if (fc.x < uCodeRect.x || fc.x >= uCodeRect.z || fc.y < uCodeRect.y || fc.y >= uCodeRect.w) return outc;
    float nl = max(1.0, uCodeSize.y - 1.0);
    vec2 rc = floor((fc - uCodeRect.xy) / uCell);
    vec2 lc = fract((fc - uCodeRect.xy) / uCell);
    float rows = floor((uCodeRect.w - uCodeRect.y) / uCell.y + 0.5);
    float tl = uTime * uCodeSpeed;              // lines typed so far
    float cur = floor(tl);
    float back = rows - 1.0 - rc.y;             // 0 = the line being typed (bottom row)
    float line = mod(cur - back, nl) + 1.0;
    vec2 ch = codeAt(rc.x, line);
    float len = codeAt(uCodeSize.x - 1.0, line).x;
    float a = 0.2;
    float glyph = codeGlyph(ch.x, lc);
    if (back == 0.0) {
        float typed = floor(min(1.0, fract(tl) * 1.35) * (len + 1.0));   // then a short pause
        if (rc.x >= typed) glyph = 0.0;
        // blinking block cursor just after the last typed character
        if (rc.x == min(typed, len) && fract(uTime * 1.8) < 0.6) { glyph = 1.0; ch.y = 0.0; a = 0.28; }
    }
    if (rc.x >= len && !(back == 0.0 && a > 0.2)) glyph = 0.0;
    // older lines fade out towards the top
    float fadeTop = smoothstep(0.0, 0.35, rc.y / max(1.0, rows));
    return outc + codeInk(ch.y) * glyph * a * fadeTop;
}

// Two passes: (1) shade the eye once per character cell into a small
// texture; (2) per pixel, stamp each cell's glyph. Pass 1 is the expensive
// one and now runs ~50x fewer times than if every pixel shaded the eye.
vec4 cellInk(vec2 cell) {                       // rgb = ink colour, a = glyph index
    vec2 sc = cell;
    if (uGlitch > 0.01) {                       // ink glitch: tear some rows sideways
        float fr = floor(uTime * 24.0);
        if (hash(vec2(cell.y, fr)) < uGlitch * 0.35)
            sc.x += floor((hash(vec2(cell.y * 1.7, fr)) - 0.5) * 34.0 * uGlitch);
    }
    vec2 p = ((sc + 0.5) * uCell - 0.5 * uRes) / uScale;
    vec3 col = shade(p, sc);
    if (uMono > 0.5) col = vec3(dot(col, vec3(0.299, 0.587, 0.114)) * 1.08);   // black & white
    // dark vignette: fade towards the screen edges and corners
    vec2 vq = ((cell + 0.5) * uCell / uRes - 0.5) * vec2(1.0, 1.25);
    col *= 1.0 - uVig * smoothstep(0.22, 0.78, length(vq));
    float lum = max(col.r, max(col.g, col.b));
    float d = (hash(cell + 0.71) - 0.5) * 1.3;
    float gi = clamp(floor(pow(lum, 0.8) * 1.15 * (uGlyphs - 1.0) + d + 0.5), 1.0, uGlyphs - 1.0);
    if (lum < 0.035) gi = 0.0;
    vec3 ink = col / max(lum, 0.001) * clamp(0.22 + lum * 1.5, 0.0, 1.25);
    return vec4(ink, gi);
}

#ifdef PASS_CELL
void main() {                                   // one fragment = one character cell
    vec4 c = cellInk(floor(gl_FragCoord.xy));
    gl_FragColor = vec4(c.rgb / 1.25, c.a / 255.0);
}
#else
void main() {
    vec2 fc = vec2(gl_FragCoord.x, uRes.y - gl_FragCoord.y);
    vec2 cell = floor(fc / uCell);
    vec2 local = fract(fc / uCell);
#ifdef PASS_STAMP
    vec4 t = texture2D(uCells, (cell + 0.5) / uGrid);
    vec4 c = vec4(t.rgb * 1.25, floor(t.a * 255.0 + 0.5));
#else
    vec4 c = cellInk(cell);                     // single pass (no framebuffer support)
#endif
    float m = c.a > 0.5 ? texture2D(uAtlas, vec2((c.a + local.x) / uGlyphs, local.y)).r : 0.0;
    vec3 outc = cBg * (1.0 - uVig * 0.5) + c.rgb * m;
    if (uCodeMode > 0.5) outc = codeWindow(fc, outc);
    if (uPlus.z > 0.0 && max(abs(fc.x - uPlus.x), abs(fc.y - uPlus.y)) < uPlus.z + 3.0) {   // the + button, top left
        vec2 q = fc - uPlus.xy;
        float r = uPlus.z, L = length(q);
        float ring = 1.0 - smoothstep(0.5, 1.5, abs(L - r));
        float arm = r * 0.5;
        float bar = max((1.0 - smoothstep(0.6, 1.6, abs(q.y))) * (1.0 - smoothstep(arm - 0.5, arm + 0.5, abs(q.x))),
                        (1.0 - smoothstep(0.6, 1.6, abs(q.x))) * (1.0 - smoothstep(arm - 0.5, arm + 0.5, abs(q.y))));
        float disc = 1.0 - smoothstep(r - 1.0, r, L);
        vec3 btn = mix(vec3(0.82), cHi, 0.35);
        outc = mix(outc, outc * 0.4 + btn * 0.10 * uPlus.w, disc);
        outc = max(outc, btn * max(ring * 0.75, bar) * mix(0.42, 1.0, uPlus.w));
    }
    gl_FragColor = vec4(outc, 1.0);
}
#endif
"""

VERT_SHADER = """
#version 120
void main() { gl_Position = gl_Vertex; }
"""

opengl32 = ctypes.WinDLL("opengl32")


class PIXELFORMATDESCRIPTOR(ctypes.Structure):
    _fields_ = [("nSize", wt.WORD), ("nVersion", wt.WORD), ("dwFlags", wt.DWORD),
                ("iPixelType", ctypes.c_ubyte), ("cColorBits", ctypes.c_ubyte)] + \
               [(n, ctypes.c_ubyte) for n in ("cRedBits", "cRedShift", "cGreenBits", "cGreenShift",
                                              "cBlueBits", "cBlueShift", "cAlphaBits", "cAlphaShift",
                                              "cAccumBits", "cAccumRedBits", "cAccumGreenBits",
                                              "cAccumBlueBits", "cAccumAlphaBits", "cDepthBits",
                                              "cStencilBits", "cAuxBuffers", "iLayerType", "bReserved")] + \
               [("dwLayerMask", wt.DWORD), ("dwVisibleMask", wt.DWORD), ("dwDamageMask", wt.DWORD)]


gdi32.ChoosePixelFormat.argtypes = [wt.HDC, ctypes.POINTER(PIXELFORMATDESCRIPTOR)]
gdi32.SetPixelFormat.argtypes = [wt.HDC, ctypes.c_int, ctypes.POINTER(PIXELFORMATDESCRIPTOR)]
gdi32.SwapBuffers.argtypes = [wt.HDC]
opengl32.wglCreateContext.restype = wt.HANDLE
opengl32.wglCreateContext.argtypes = [wt.HDC]
opengl32.wglMakeCurrent.argtypes = [wt.HDC, wt.HANDLE]
opengl32.wglDeleteContext.argtypes = [wt.HANDLE]
opengl32.wglGetProcAddress.restype = ctypes.c_void_p
opengl32.wglGetProcAddress.argtypes = [ctypes.c_char_p]
opengl32.glGetString.restype = ctypes.c_char_p
opengl32.glGetString.argtypes = [wt.UINT]
opengl32.glViewport.argtypes = [ctypes.c_int] * 4
opengl32.glBegin.argtypes = [wt.UINT]
opengl32.glVertex2f.argtypes = [ctypes.c_float] * 2
opengl32.glGenTextures.argtypes = [ctypes.c_int, ctypes.POINTER(wt.UINT)]
opengl32.glGenLists.restype = wt.UINT
opengl32.glGenLists.argtypes = [ctypes.c_int]
opengl32.glNewList.argtypes = [wt.UINT, wt.UINT]
opengl32.glCallList.argtypes = [wt.UINT]
opengl32.glBindTexture.argtypes = [wt.UINT, wt.UINT]
opengl32.glTexParameteri.argtypes = [wt.UINT, wt.UINT, ctypes.c_int]
opengl32.glPixelStorei.argtypes = [wt.UINT, ctypes.c_int]
opengl32.glTexImage2D.argtypes = [wt.UINT, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wt.UINT, wt.UINT, ctypes.c_void_p]
opengl32.glReadPixels.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                  wt.UINT, wt.UINT, ctypes.c_void_p]

GL_TEXTURE_2D, GL_LUMINANCE, GL_UNSIGNED_BYTE, GL_RGB = 0x0DE1, 0x1909, 0x1401, 0x1907
GL_NEAREST, GL_TEXTURE_MIN_FILTER, GL_TEXTURE_MAG_FILTER = 0x2600, 0x2801, 0x2800
GL_UNPACK_ALIGNMENT, GL_PACK_ALIGNMENT, GL_QUADS = 0x0CF5, 0x0D05, 0x0007
GL_FRAGMENT_SHADER, GL_VERTEX_SHADER, GL_COMPILE_STATUS, GL_LINK_STATUS = 0x8B30, 0x8B31, 0x8B81, 0x8B82


def default_shape():
    """The hunter-eye opening: corners in eye units (y down), lid heights and peaks."""
    w, y = 1.26, 0.12
    return {"inner": [-w, y + CANTHAL_TILT * w], "outer": [w, y - CANTHAL_TILT * w],
            "upper": 0.31, "lower": 0.39, "upper_peak": 0.0, "lower_peak": -0.15}


def shape_file():
    return os.path.join(SETTINGS_DIR, "shape.json")


def load_shape():
    shape = default_shape()
    try:
        with open(shape_file(), encoding="utf-8") as f:
            saved = json.load(f)
        for k, v in saved.items():
            if k in shape and isinstance(v, type(shape[k])):
                shape[k] = [float(a) for a in v] if isinstance(v, list) else float(v)
    except (OSError, ValueError, TypeError):
        pass
    return shape


def save_shape(shape):
    try:
        os.makedirs(SETTINGS_DIR, exist_ok=True)
        with open(shape_file(), "w", encoding="utf-8") as f:
            json.dump(shape, f, indent=1)
    except OSError:
        pass


def forget_shape():
    try:
        os.remove(shape_file())
    except OSError:
        pass


class GpuEye:
    """Gaze physics for the shader eye; looks like one eye to the Brain."""

    def __init__(self, width, height):
        self.width, self.height = width, height
        S = min(height * 0.40, width * 0.23) * EYE_SCALE
        self.S = S
        self.eyes = [Eye(width / 2, height / 2, S * 1.4, S * 0.62, 1)]
        self.gap = S * 0.5
        self.yaw = self.pitch = self.vyaw = self.vpitch = 0.0
        self.glitch = 0.0
        self.pupil = 0.34
        self.target = load_shape()               # the shape being edited / saved
        self.shape = json.loads(json.dumps(self.target))   # the shape on screen (eases to target)
        self.active = None                       # handle being dragged: 0 inner 1 outer 2 upper 3 lower
        self.grab = None
        self.was_down = False

    def step(self, st):
        dt = st["dt"]
        e = self.eyes[0]
        if st.get("tear") is not None:
            self.glitch = 1.0
        elif st.get("click"):
            self.glitch = max(self.glitch, 0.6)
        self.glitch = max(0.0, self.glitch - dt * 3.2)
        my, mp = (0.60, 0.24) if HUNTER_EYES else (0.72, 0.36)
        ty = max(-my, min(my, e.gx / (e.ew * 0.5) * my))
        tp = max(-mp, min(mp, e.gy / (e.eh * 0.55) * mp))
        sp = max(0.1, GAZE_SPEED / 40.0)         # "follow speed" setting
        k, d = 420.0 * sp, 36.0 * math.sqrt(sp)  # quick, slightly springy saccade
        self.vyaw += ((ty - self.yaw) * k - self.vyaw * d) * dt
        self.vpitch += ((tp - self.pitch) * k - self.vpitch * d) * dt
        self.yaw += self.vyaw * dt
        self.pitch += self.vpitch * dt
        cx, cy = st["cursor"]
        prox = max(0.0, 1 - math.hypot(cx - e.cx, cy - e.cy) / (self.S * 1.6))
        want = 0.34 + (st["pupil"] - 0.29) * 1.4 - 0.12 * prox - 0.1 * self.glitch
        self.pupil += (max(0.16, min(0.5, want)) - self.pupil) * min(1.0, dt * 8)
        self.edit(st, cx, cy, dt)
        lx = max(-1.0, min(1.0, (cx - e.cx) / self.S))
        ly = max(-1.0, min(1.0, (cy - e.cy) / self.S))
        return dict(gaze=(self.yaw, self.pitch), open=min(1.1, st["open"][0]), pupil=self.pupil,
                    glitch=self.glitch, light=(lx, ly), lit=st["light"][0][2], time=st["time"],
                    shape=self.shape)


def _lid_frame(sh, px, py):
    """Cursor in the lid frame: (t along the eye -1..1, height off the corner line, w, slope)."""
    (ix, iy), (ox, oy) = sh["inner"], sh["outer"]
    w = max(0.2, (ox - ix) / 2)
    sl = (oy - iy) / (2 * w)
    dx, dy = px - (ix + ox) / 2, py - (iy + oy) / 2
    return dx / w, dy - sl * dx, w, sl


def _skew(t, peak):
    return _clamp((t - peak) / (1 + peak if t < peak else 1 - peak), -1.0, 1.0)


def _upper_f(t, peak):                           # same curves as the shader
    u = _skew(t, peak)
    a = abs(u)
    return max(0.0, 1 - a ** 1.6) ** 1.45 if u < 0 else max(0.0, 1 - a ** 2.2) ** 1.35


def _lower_f(t, peak):
    u = _skew(t, peak)
    return max(0.0, 1 - u * u) ** 1.35


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _gpu_edit(self, st, cx, cy, dt):
    """Grab the eye anywhere along a lid (or at a corner) and drag to reshape it.
    The shape sticks; right-click resets it."""
    px = (cx - self.width / 2) / self.S
    py = (cy - self.height / 2) / self.S
    down = bool(st.get("drag_on")) and EDIT_SHAPE
    if down and not self.was_down:               # a press: what part of the eye is under it?
        sh = self.shape
        t, ly, w, sl = _lid_frame(sh, px, py)
        reach = 0.16                             # how close to a lid line counts (eye units)
        self.active = None
        di = math.hypot(px - sh["inner"][0], py - sh["inner"][1])
        do = math.hypot(px - sh["outer"][0], py - sh["outer"][1])
        if min(di, do) < 0.3 and abs(t) > 0.75:
            self.active = 0 if di < do else 1
        elif abs(t) <= 1.0:
            up = -sh["upper"] * _upper_f(t, sh["upper_peak"])
            lo = sh["lower"] * _lower_f(t, sh["lower_peak"])
            du, dl = abs(ly - up), abs(ly - lo)
            if min(du, dl) < reach:
                self.active = 2 if du <= dl else 3
                peak = sh["upper_peak"] if self.active == 2 else sh["lower_peak"]
                f = (_upper_f if self.active == 2 else _lower_f)(t, peak)
                # remember where along the lid it was grabbed
                self.grab = (px, peak, max(0.3, f))
    if down and self.active is not None:
        t = self.target
        if self.active == 0:
            t["inner"] = [_clamp(px, -2.4, t["outer"][0] - 0.5), _clamp(py, -0.9, 1.0)]
        elif self.active == 1:
            t["outer"] = [_clamp(px, t["inner"][0] + 0.5, 2.4), _clamp(py, -0.9, 1.0)]
        else:
            # the grabbed point follows the cursor: sideways slides the lid's
            # high point, up/down sets how far the lid opens
            gx, peak0, f = self.grab
            _, ly, w, _ = _lid_frame(t, px, py)
            peak = _clamp(peak0 + (px - gx) / w, -0.7, 0.7)
            if self.active == 2:
                t["upper"], t["upper_peak"] = _clamp(-ly / f, 0.03, 0.95), peak
            else:
                t["lower"], t["lower_peak"] = _clamp(ly / f, 0.03, 0.95), peak
    if not down and self.was_down and self.active is not None:
        save_shape(self.target)                  # it sticks, across restarts too
        self.active = None
    self.was_down = down
    if st.get("rclick") and EDIT_SHAPE:
        self.target = default_shape()
        forget_shape()
        self.active = None
    # ease the visible shape towards the target (snappy while dragging)
    k = 1 - math.exp(-dt * (40 if self.active is not None else 12))
    for key, v in self.target.items():
        if isinstance(v, list):
            self.shape[key] = [a + (b - a) * k for a, b in zip(self.shape[key], v)]
        else:
            self.shape[key] += (v - self.shape[key]) * k


GpuEye.edit = _gpu_edit


class GLRenderer:
    """Draws the shader eye into a window with OpenGL (raw ctypes, no packages)."""

    def __init__(self, hwnd, width, height):
        self.hwnd, self.w, self.h = hwnd, width, height
        self.dc = user32.GetDC(hwnd)
        pfd = PIXELFORMATDESCRIPTOR()
        pfd.nSize, pfd.nVersion = ctypes.sizeof(pfd), 1
        pfd.dwFlags = 0x4 | 0x20 | 0x1             # draw to window | opengl | double buffer
        pfd.cColorBits = 32
        fmt = gdi32.ChoosePixelFormat(self.dc, ctypes.byref(pfd))
        if not fmt or not gdi32.SetPixelFormat(self.dc, fmt, ctypes.byref(pfd)):
            raise RuntimeError("no OpenGL pixel format")
        self.ctx = opengl32.wglCreateContext(self.dc)
        if not self.ctx or not opengl32.wglMakeCurrent(self.dc, self.ctx):
            raise RuntimeError("could not create an OpenGL context")
        self.renderer_name = (opengl32.glGetString(0x1F01) or b"?").decode(errors="replace")
        f = self.fn
        self.glCreateShader = f("glCreateShader", wt.UINT, wt.UINT)
        self.glShaderSource = f("glShaderSource", None, wt.UINT, ctypes.c_int,
                                ctypes.POINTER(ctypes.c_char_p), ctypes.c_void_p)
        self.glCompileShader = f("glCompileShader", None, wt.UINT)
        self.glGetShaderiv = f("glGetShaderiv", None, wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_int))
        self.glGetShaderInfoLog = f("glGetShaderInfoLog", None, wt.UINT, ctypes.c_int, ctypes.c_void_p, ctypes.c_char_p)
        self.glCreateProgram = f("glCreateProgram", wt.UINT)
        self.glAttachShader = f("glAttachShader", None, wt.UINT, wt.UINT)
        self.glLinkProgram = f("glLinkProgram", None, wt.UINT)
        self.glGetProgramiv = f("glGetProgramiv", None, wt.UINT, wt.UINT, ctypes.POINTER(ctypes.c_int))
        self.glGetProgramInfoLog = f("glGetProgramInfoLog", None, wt.UINT, ctypes.c_int, ctypes.c_void_p, ctypes.c_char_p)
        self.glUseProgram = f("glUseProgram", None, wt.UINT)
        self.glGetUniformLocation = f("glGetUniformLocation", ctypes.c_int, wt.UINT, ctypes.c_char_p)
        self.glUniform1f = f("glUniform1f", None, ctypes.c_int, ctypes.c_float)
        self.glUniform2f = f("glUniform2f", None, ctypes.c_int, ctypes.c_float, ctypes.c_float)
        self.glUniform4f = f("glUniform4f", None, ctypes.c_int, *[ctypes.c_float] * 4)
        self.glUniform3f = f("glUniform3f", None, ctypes.c_int, ctypes.c_float, ctypes.c_float, ctypes.c_float)
        self.glUniform1i = f("glUniform1i", None, ctypes.c_int, ctypes.c_int)
        swap = opengl32.wglGetProcAddress(b"wglSwapIntervalEXT")
        if swap:
            ctypes.WINFUNCTYPE(wt.BOOL, ctypes.c_int)(swap)(0)   # we pace frames ourselves
        self.loc, self.cur = {}, None
        self.two_pass = False
        self.vsync = False                       # True: pace frames on the compositor (DwmFlush)
        try:
            self.setup_two_pass()
        except Exception as exc:                  # no framebuffer objects: one (slower) pass
            print("two-pass rendering unavailable:", exc)
            self.p1 = self.p2 = self.build(VERT_SHADER, FRAG_SHADER)
        self.progs = [self.p1] if self.p1 == self.p2 else [self.p1, self.p2]
        self.prog = self.p1
        self.quad = opengl32.glGenLists(1)       # the full-screen quad, recorded once
        opengl32.glNewList(self.quad, 0x1300)    # GL_COMPILE
        opengl32.glBegin(GL_QUADS)
        for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)):
            opengl32.glVertex2f(x, y)
        opengl32.glEnd()
        opengl32.glEndList()
        self.font_atlas()
        self.all(self.glUniform2f, "uRes", float(self.w), float(self.h))
        self.all(self.glUniform2f, "uCell", float(self.cw), float(self.ch))
        self.all(self.glUniform1f, "uTilt", CANTHAL_TILT)
        self.all(self.glUniform1f, "uVig", VIGNETTE)
        self.all(self.glUniform1f, "uHunter", 1.0 if HUNTER_EYES else 0.0)
        self.set_theme("amethyst")

    def setup_two_pass(self):
        f = self.fn
        self.glGenFramebuffers = f("glGenFramebuffers", None, ctypes.c_int, ctypes.POINTER(wt.UINT))
        self.glBindFramebuffer = f("glBindFramebuffer", None, wt.UINT, wt.UINT)
        self.glFramebufferTexture2D = f("glFramebufferTexture2D", None, wt.UINT, wt.UINT, wt.UINT, wt.UINT, ctypes.c_int)
        self.glCheckFramebufferStatus = f("glCheckFramebufferStatus", wt.UINT, wt.UINT)
        head, rest = FRAG_SHADER.split("\n", 2)[1], FRAG_SHADER.split("\n", 2)[2]
        self.p1 = self.build(VERT_SHADER, "\n" + head + "\n#define PASS_CELL\n" + rest)
        self.p2 = self.build(VERT_SHADER, "\n" + head + "\n#define PASS_STAMP\n" + rest)
        self.two_pass = True

    def make_cell_target(self):
        """The small texture pass 1 renders into: one texel per character cell."""
        self.cols, self.rows = -(-self.w // self.cw), -(-self.h // self.ch)
        active = self.fn("glActiveTexture", None, wt.UINT)
        active(0x84C0 + 3)
        t = wt.UINT()
        opengl32.glGenTextures(1, ctypes.byref(t))
        opengl32.glBindTexture(GL_TEXTURE_2D, t.value)
        opengl32.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        opengl32.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
        opengl32.glTexImage2D(GL_TEXTURE_2D, 0, 0x8058, self.cols, self.rows, 0,   # RGBA8
                              0x1908, GL_UNSIGNED_BYTE, None)                       # GL_RGBA
        active(0x84C0)
        fb = wt.UINT()
        self.glGenFramebuffers(1, ctypes.byref(fb))
        self.fbo = fb.value
        self.glBindFramebuffer(0x8D40, self.fbo)                                    # GL_FRAMEBUFFER
        self.glFramebufferTexture2D(0x8D40, 0x8CE0, GL_TEXTURE_2D, t.value, 0)      # COLOR_ATTACHMENT0
        ok = self.glCheckFramebufferStatus(0x8D40) == 0x8CD5                         # COMPLETE
        self.glBindFramebuffer(0x8D40, 0)
        if not ok:
            raise RuntimeError("framebuffer incomplete")
        self.all(self.glUniform1i, "uCells", 3)
        self.all(self.glUniform2f, "uGrid", float(self.cols), float(self.rows))

    def use(self, prog):
        if self.cur != prog:
            self.glUseProgram(prog)
            self.cur = prog

    def loc_of(self, prog, name):
        key = (prog, name)
        if key not in self.loc:
            self.loc[key] = self.glGetUniformLocation(prog, name.encode())
        return self.loc[key]

    def all(self, fn, name, *vals):
        """Set a uniform on every program that uses it (for rare changes)."""
        for p in self.progs:
            loc = self.loc_of(p, name)
            if loc >= 0:
                self.use(p)
                fn(loc, *vals)

    def fn(self, name, restype, *argtypes):
        addr = opengl32.wglGetProcAddress(name.encode())
        if not addr or addr in (1, 2, 3, -1):
            raise RuntimeError(f"OpenGL function {name} unavailable")
        return ctypes.WINFUNCTYPE(restype, *argtypes)(addr)

    def build(self, vsrc, fsrc):
        prog = self.glCreateProgram()
        for kind, src in ((GL_VERTEX_SHADER, vsrc), (GL_FRAGMENT_SHADER, fsrc)):
            sh = self.glCreateShader(kind)
            arr = (ctypes.c_char_p * 1)(src.encode())
            self.glShaderSource(sh, 1, arr, None)
            self.glCompileShader(sh)
            ok = ctypes.c_int()
            self.glGetShaderiv(sh, GL_COMPILE_STATUS, ctypes.byref(ok))
            if not ok.value:
                log = ctypes.create_string_buffer(4096)
                self.glGetShaderInfoLog(sh, 4096, None, log)
                raise RuntimeError("shader compile failed:\n" + log.value.decode(errors="replace"))
            self.glAttachShader(prog, sh)
        self.glLinkProgram(prog)
        ok = ctypes.c_int()
        self.glGetProgramiv(prog, GL_LINK_STATUS, ctypes.byref(ok))
        if not ok.value:
            log = ctypes.create_string_buffer(4096)
            self.glGetProgramInfoLog(prog, 4096, None, log)
            raise RuntimeError("shader link failed:\n" + log.value.decode(errors="replace"))
        return prog

    def u(self, name):
        """Uniform location in the program currently in use."""
        return self.loc_of(self.cur, name)

    def font_atlas(self):
        global FONT_SIZE
        saved, FONT_SIZE = FONT_SIZE, GPU_FONT_SIZE
        try:
            masks, cw, ch = make_glyphs()
        finally:
            FONT_SIZE = saved
        self.cw, self.ch = cw, ch
        if self.two_pass:
            try:
                self.make_cell_target()
            except Exception as exc:
                print("two-pass rendering unavailable:", exc)
                self.two_pass = False
                self.p1 = self.p2 = self.build(VERT_SHADER, FRAG_SHADER)
                self.progs = [self.p1]
        idx = [ord(c) - 32 for c in GPU_RAMP]
        atlas = np.concatenate([masks[i] for i in idx], axis=1)            # (ch, n*cw)
        atlas = np.ascontiguousarray(np.clip(atlas * 255 + 0.5, 0, 255).astype(np.uint8))
        self.atlas_bytes = atlas
        tex = wt.UINT()
        opengl32.glGenTextures(1, ctypes.byref(tex))
        opengl32.glBindTexture(GL_TEXTURE_2D, tex.value)
        opengl32.glPixelStorei(GL_UNPACK_ALIGNMENT, 1)
        opengl32.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
        opengl32.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
        opengl32.glTexImage2D(GL_TEXTURE_2D, 0, GL_LUMINANCE, atlas.shape[1], atlas.shape[0], 0,
                              GL_LUMINANCE, GL_UNSIGNED_BYTE, atlas.ctypes.data)
        self.all(self.glUniform1i, "uAtlas", 0)
        self.all(self.glUniform1f, "uGlyphs", float(len(GPU_RAMP)))
        # the code window: a full ASCII font, and the source text to scroll
        full = np.concatenate(list(masks), axis=1)                       # (ch, 96*cw)
        full = np.ascontiguousarray(np.clip(full * 255 + 0.5, 0, 255).astype(np.uint8))
        code = code_texture()
        self.code_lines = code.shape[0]
        active = self.fn("glActiveTexture", None, wt.UINT)
        for unit, (fmt, img, name) in enumerate(((GL_LUMINANCE, full, "uAscii"),
                                                  (0x190A, code, "uCode")), 1):   # LUMINANCE_ALPHA
            active(0x84C0 + unit)                                         # GL_TEXTURE0 + unit
            t = wt.UINT()
            opengl32.glGenTextures(1, ctypes.byref(t))
            opengl32.glBindTexture(GL_TEXTURE_2D, t.value)
            opengl32.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_NEAREST)
            opengl32.glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_NEAREST)
            opengl32.glTexImage2D(GL_TEXTURE_2D, 0, fmt, img.shape[1], img.shape[0], 0,
                                  fmt, GL_UNSIGNED_BYTE, img.ctypes.data)
            self.all(self.glUniform1i, name, unit)
        active(0x84C0)
        self.all(self.glUniform2f, "uCodeSize", float(CODE_TEX_W), float(self.code_lines))
        self.code_mode = 0

    def set_theme(self, name, st=None):
        t = effective_theme(name, st)
        for key, uname in (("bg", "cBg"), ("skin", "cSkin"), ("sclera", "cSclera"), ("vein", "cVein"),
                           ("deep", "cDeep"), ("iris", "cIris"), ("hi", "cHi"), ("glint", "cGlint")):
            self.all(self.glUniform3f, uname, *_rgb(t[key]))
        self.all(self.glUniform1f, "uPupilShape", float(t["pupil"]))
        self.all(self.glUniform1f, "uPrism", float(t["prism"]))
        self.all(self.glUniform1f, "uMono", float(t.get("mono", 0)))
        if st:
            self.set_code(st)
            self.all(self.glUniform1f, "uVig", float(st.get("vignette", VIGNETTE)))
            self.all(self.glUniform1f, "uHunter", 1.0 if st.get("hunter", HUNTER_EYES) else 0.0)

    def set_code(self, st):
        """Place the scrolling code window (in whole character cells)."""
        name = str(st.get("code_window", "Off")).title()
        mode = CODE_POSITIONS.index(name) if name in CODE_POSITIONS else 0
        cols, rows = self.w // self.cw, self.h // self.ch
        pw = min(cols - 6, max(60, round(cols * 0.30)))
        x0 = {1: 3, 2: cols - pw - 3, 3: (cols - pw) // 2}.get(mode, 0)
        y0, y1 = round(rows * 0.09), rows - round(rows * 0.09)
        if mode == 4:
            x0, pw = 4, cols - 8
        self.all(self.glUniform4f, "uCodeRect", x0 * self.cw, y0 * self.ch, (x0 + pw) * self.cw, y1 * self.ch)
        self.all(self.glUniform1f, "uCodeMode", float(mode))
        try:
            speed = max(0.5, min(80.0, float(st.get("code_speed", 8.0))))
        except (TypeError, ValueError):
            speed = 8.0
        self.all(self.glUniform1f, "uCodeSpeed", speed)

    def draw(self, g, scale, swap=True):
        U1, U2, U4 = self.glUniform1f, self.glUniform2f, self.glUniform4f
        u = self.u
        t = float(g["time"] % 10000.0)
        sh = g.get("shape") or default_shape()
        # pass 1: shade the eye, one fragment per character cell
        self.use(self.p1)
        if self.two_pass:
            self.glBindFramebuffer(0x8D40, self.fbo)
            opengl32.glViewport(0, 0, self.cols, self.rows)
        else:
            opengl32.glViewport(0, 0, self.w, self.h)
        U1(u("uScale"), float(scale))
        U1(u("uTime"), t)
        U2(u("uGaze"), *g["gaze"])
        U2(u("uCornerI"), *sh["inner"])
        U2(u("uCornerO"), *sh["outer"])
        U4(u("uLid"), sh["upper"], sh["lower"], sh["upper_peak"], sh["lower_peak"])
        U1(u("uOpen"), g["open"])
        U1(u("uPupil"), g["pupil"])
        U1(u("uGlitch"), g["glitch"])
        U2(u("uLight"), *g["light"])
        U1(u("uLit"), g["lit"])
        if self.two_pass:
            opengl32.glCallList(self.quad)
            # pass 2: stamp the glyphs at full resolution
            self.glBindFramebuffer(0x8D40, 0)
            opengl32.glViewport(0, 0, self.w, self.h)
            self.use(self.p2)
            U1(u("uTime"), t)
        U4(u("uPlus"), *g.get("plus", (0.0, 0.0, 0.0, 0.0)))
        opengl32.glCallList(self.quad)
        if swap:
            if self.vsync:
                # wait for the compositor's next refresh without spinning the
                # CPU (blocking inside SwapBuffers busy-waits in some drivers)
                opengl32.glFlush()
                if dwmapi.DwmFlush() != 0:
                    self.vsync = False
            gdi32.SwapBuffers(self.dc)

    def read_pixels(self):
        """Current back buffer as an (h, w, 3) RGB array (for tests)."""
        buf = np.empty((self.h, self.w, 3), np.uint8)
        opengl32.glPixelStorei(GL_PACK_ALIGNMENT, 1)
        opengl32.glReadPixels(0, 0, self.w, self.h, GL_RGB, GL_UNSIGNED_BYTE, buf.ctypes.data)
        return buf[::-1]

    def close(self):
        opengl32.wglMakeCurrent(None, None)
        opengl32.wglDeleteContext(self.ctx)
        user32.ReleaseDC(self.hwnd, self.dc)


try:
    dwmapi = ctypes.WinDLL("dwmapi")
except OSError:
    dwmapi = None


def refresh_rate():
    dc = user32.GetDC(None)
    hz = gdi32.GetDeviceCaps(dc, 116)                     # VREFRESH
    user32.ReleaseDC(None, dc)
    return hz if 30 <= hz <= 500 else 60


kernel32.CreateWaitableTimerExW.restype = wt.HANDLE
kernel32.CreateWaitableTimerExW.argtypes = [ctypes.c_void_p, wt.LPCWSTR, wt.DWORD, wt.DWORD]
kernel32.SetWaitableTimer.argtypes = [wt.HANDLE, ctypes.POINTER(ctypes.c_longlong), ctypes.c_long,
                                      ctypes.c_void_p, ctypes.c_void_p, wt.BOOL]


class FramePacer:
    """Sleeps precisely until the next frame without burning CPU."""

    def __init__(self):
        # high-resolution waitable timer (Windows 10 1803+): ~0.5 ms accuracy
        self.timer = kernel32.CreateWaitableTimerExW(None, None, 0x2, 0x1F0003)
        self.next = time.perf_counter()

    def wait_until(self, t, pump):
        while True:
            left = t - time.perf_counter()
            if left <= 0:
                return
            if self.timer:
                due = ctypes.c_longlong(-max(1, int(min(left, 0.02) * 1e7)))
                kernel32.SetWaitableTimer(self.timer, ctypes.byref(due), 0, None, None, False)
                kernel32.WaitForSingleObject(self.timer, 100)
            else:
                time.sleep(min(left, 0.02))
            pump()


class App:
    def __init__(self, preview=False, theme=THEME):
        self.preview = preview
        self.theme_name = theme
        self.stop_event = kernel32.CreateEventW(None, True, False, STOP_EVENT_NAME)
        kernel32.ResetEvent(self.stop_event)       # clear any stale stop request
        mx, my, mw, mh = primary_monitor()
        if preview:
            mw, mh = int(mw * 0.6), int(mh * 0.6)
            mx, my = mx + 60, my + 60
        self.mx, self.my, self.mw, self.mh = mx, my, mw, mh

        self.gl = None
        self.hwnd = self.create_window()
        if USE_GPU:
            try:
                self.gl = GLRenderer(self.hwnd, mw, mh)
            except Exception as exc:              # no usable OpenGL: CPU fallback
                print("GPU renderer unavailable, using CPU:", exc)
                self.gl = None
        if self.gl:
            self.theme_order = GPU_THEME_ORDER
            theme = TO_GPU_THEME.get(theme, theme)
            if theme not in GPU_THEMES:
                theme = GPU_THEME_ORDER[0]
            self.theme_name = theme
            self.renderer = self.eye = GpuEye(mw, mh)
            self.eye.S0 = self.eye.S
            self.settings_seen = self.settings_stamp()
            self.settings = load_settings()
            self.apply_settings()
            self.setup_common(mx, my, mw, mh, preview)
            return
        self.theme_order = THEME_ORDER
        theme = TO_CPU_THEME.get(theme, theme)
        if theme not in THEME_ORDER:
            theme = THEME
        self.theme_name = theme
        self.fps = FPS
        self.masks, cw, ch = make_glyphs()
        cols, rows = mw // cw, mh // ch
        self.x0, self.y0 = (mw - cols * cw) // 2, (mh - rows * ch) // 2
        self.cw, self.ch, self.cols, self.rows = cw, ch, cols, rows
        self.grid = (cols, rows, cw, ch, self.x0, self.y0, mw, mh)
        self.renderers = {}
        self.renderer = self.make_renderer(theme)

        self.frame = DIB(mw, mh)
        self.cells = self.frame.px[self.y0:self.y0 + rows * ch, self.x0:self.x0 + cols * cw] \
            .reshape(rows, ch, cols, cw, 4)
        self.load_palette(theme)
        self.prev_codes = np.zeros((rows, cols), np.uint8)
        self.prev_layer = np.full((rows, cols), 255, np.uint8)
        self.setup_common(mx, my, mw, mh, preview)

    def setup_common(self, mx, my, mw, mh, preview):
        self.brain = Brain()
        if not preview:
            self.mode = attach_behind_icons(self.hwnd, mx, my, mw, mh)
        else:
            self.mode = "preview window"
        self.last = time.perf_counter()
        self.plus_hover = 0.0
        if not hasattr(self, "settings"):
            self.settings = default_settings()
        self.running = True
        self.exit_requested = False
        self.frames = 0
        self.mouse_was_down = key_down(VK_LBUTTON)
        self.theme_key_was_down = False
        self.pending_theme = None
        self.last_keep = 0.0

    # --- window ---------------------------------------------------------------
    def create_window(self):
        self._proc = WNDPROC(self.wndproc)          # keep a reference alive
        inst = kernel32.GetModuleHandleW(None)
        wc = WNDCLASSW()
        wc.lpfnWndProc = self._proc
        wc.hInstance = inst
        wc.hCursor = user32.LoadCursorW(None, ctypes.c_void_p(32512))
        wc.lpszClassName = "AsciiEyesWallpaperWnd"
        wc.style = 0x20                             # CS_OWNDC (needed for OpenGL)
        user32.RegisterClassW(ctypes.byref(wc))     # fails harmlessly if already registered
        if self.preview:
            style, ex = WS_OVERLAPPEDWINDOW, 0
            r = wt.RECT(0, 0, self.mw, self.mh)
            user32.AdjustWindowRectEx(ctypes.byref(r), style, False, ex)
            x, y, w, h = self.mx, self.my, r.right - r.left, r.bottom - r.top
        else:
            style, ex = WS_POPUP, WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE
            x, y, w, h = self.mx, self.my, self.mw, self.mh
        hwnd = user32.CreateWindowExW(ex, wc.lpszClassName, "ASCII Eyes Wallpaper", style,
                                      x, y, w, h, None, None, inst, None)
        if not hwnd:
            raise ctypes.WinError(ctypes.get_last_error())
        if self.preview:
            user32.ShowWindow(hwnd, 5)
        return hwnd

    def wndproc(self, hwnd, msg, wp, lp):
        if msg == WM_ERASEBKGND:
            return 1
        if msg == WM_PAINT:
            ps = PAINTSTRUCT()
            dc = user32.BeginPaint(hwnd, ctypes.byref(ps))
            if not getattr(self, "gl", None) and getattr(self, "frame", None):
                gdi32.BitBlt(dc, 0, 0, self.mw, self.mh, self.frame.dc, 0, 0, SRCCOPY)
            user32.EndPaint(hwnd, ctypes.byref(ps))
            return 0
        if msg == WM_CLOSE:
            self.quit()
            return 0
        if msg == WM_DESTROY:
            self.running = False
            return 0
        return user32.DefWindowProcW(hwnd, msg, wp, lp)

    def pump(self):
        msg = wt.MSG()
        while user32.PeekMessageW(ctypes.byref(msg), None, 0, 0, 1):
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))

    # --- themes -----------------------------------------------------------------
    def make_renderer(self, name):
        kind = "crimson" if name == "crimson" else "pair"
        r = self.renderers.get(kind)
        if r is None:
            r = (CrimsonRenderer if kind == "crimson" else Renderer)(*self.grid)
            self.renderers[kind] = r
        if kind == "pair":
            r.theme = THEMES[name]
        return r

    def load_palette(self, name):
        """Pre-render every (colour, character) tile for this theme."""
        bg = hex_bgra(theme_background(name))
        cols = np.stack([bg] + [hex_bgra(c) for c in theme_colors(name)])     # layer 0 = bg
        tiles = bg + self.masks[None, :, :, :, None] * (cols[:, None, None, None, :] - bg)
        self.tiles = np.clip(tiles + 0.5, 0, 255).astype(np.uint8)        # (L, 96, ch, cw, 4)
        self.frame.px[:] = bg.astype(np.uint8)
        self.prev_layer = np.full((self.rows, self.cols), 255, np.uint8)  # force a full redraw

    # --- settings (+ button) ------------------------------------------------------
    def apply_settings(self):
        global GAZE_SPEED
        st = self.settings
        self.gl.set_theme(self.theme_name, st)
        try:
            scale = max(0.3, min(2.5, float(st.get("eye_scale", 1.0))))
            GAZE_SPEED = max(2.0, min(200.0, float(st.get("gaze_speed", 40.0))))
            fps = int(st.get("fps") or 0)
        except (TypeError, ValueError):
            scale, fps = 1.0, 0
        self.eye.S = self.eye.S0 * scale
        hz = refresh_rate()
        self.fps = max(20, min(360, fps)) if fps else (GPU_FPS or hz)
        # at the monitor's own rate, let the compositor pace us (smooth, ~no CPU)
        self.gl.vsync = dwmapi is not None and self.fps >= hz - 1
        reset = st.get("shape_reset", 0)
        if getattr(self, "shape_reset_seen", None) not in (None, reset):
            self.eye.target = default_shape()      # "Reset eye shape" pressed in settings
            forget_shape()
        self.shape_reset_seen = reset

    def settings_stamp(self):
        stamp = []
        for path in (settings_file(), THEME_FILE):
            try:
                stamp.append(os.path.getmtime(path))
            except OSError:
                stamp.append(0)
        return tuple(stamp)

    def check_settings(self, now):
        """Pick up changes written by the settings window (live)."""
        if now - getattr(self, "last_settings_check", 0) < 0.25:
            return
        self.last_settings_check = now
        stamp = self.settings_stamp()
        if stamp == self.settings_seen:
            return
        self.settings_seen = stamp
        self.settings = load_settings()
        name = load_theme()
        name = TO_GPU_THEME.get(name, name)
        if name in GPU_THEMES:
            self.theme_name = name
        self.apply_settings()

    def plus_geometry(self):
        """Centre (local pixels, y down) and radius of the + button."""
        r = max(9, round(13 * self.mh / 1080))
        return r + max(10, round(16 * self.mh / 1080)), r + max(10, round(16 * self.mh / 1080)), r

    def open_settings(self):
        try:
            if FROZEN:
                cmd = [sys.executable, "--settings"]
            else:
                pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
                cmd = [pyw if os.path.exists(pyw) else sys.executable, os.path.abspath(__file__), "--settings"]
            subprocess.Popen(cmd, creationflags=0x08000000)
        except OSError as exc:
            print("could not open settings:", exc)

    def set_theme(self, name):
        """Switch theme in place and remember the choice."""
        self.theme_name = name
        if self.gl:
            self.gl.set_theme(name, self.settings)
            save_theme(name)
            return
        self.renderer = self.make_renderer(name)
        self.load_palette(name)
        save_theme(name)

    def check_theme_hotkey(self, now):
        """Ctrl+Alt+Shift+T: blink, and open her eyes in the next theme."""
        down = key_down(VK_CONTROL) and key_down(VK_MENU) and key_down(VK_SHIFT) and key_down(ord("T"))
        if down and not self.theme_key_was_down:
            order = self.theme_order
            nxt = order[(order.index(self.theme_name) + 1) % len(order)]
            self.brain.start_blink(now, 0.08, 0.16, 0.22)
            self.pending_theme = (now + 0.1, nxt)
        self.theme_key_was_down = down
        if self.pending_theme and now >= self.pending_theme[0]:
            self.set_theme(self.pending_theme[1])
            self.pending_theme = None

    # --- lifecycle --------------------------------------------------------------
    def quit(self):
        self.exit_requested = True
        if self.running:
            self.running = False
            if user32.IsWindow(self.hwnd):
                user32.DestroyWindow(self.hwnd)

    def should_stop(self):
        if kernel32.WaitForSingleObject(self.stop_event, 0) == 0:
            return True
        return key_down(VK_CONTROL) and key_down(VK_MENU) and key_down(VK_SHIFT) and key_down(ord("Q"))

    def desktop_click(self):
        """True on the frame a left click lands on the desktop (or preview)."""
        down = key_down(VK_LBUTTON)
        pressed = down and not self.mouse_was_down
        self.mouse_was_down = down
        if not (pressed and REACT_TO_CLICKS):
            return False
        fg = user32.GetForegroundWindow()
        if self.preview:
            return fg == self.hwnd
        return class_name(fg) in ("Progman", "WorkerW")

    def desktop_drag(self):
        """True while the left button is held after being pressed on the desktop."""
        down = key_down(VK_LBUTTON)
        if not down:
            self.drag_ok = False
        elif not getattr(self, "drag_was_down", False):
            # decide once, at the press: was it on the desktop (or our preview)?
            self.drag_ok = self.on_desktop()
            if self.drag_ok and self.gl and self.settings.get("show_plus", True):
                px, py, pr = self.plus_geometry()
                cx, cy = cursor_pos()
                if self.preview:
                    o = wt.POINT(0, 0)
                    user32.ClientToScreen(self.hwnd, ctypes.byref(o))
                    ox, oy = o.x, o.y
                else:
                    ox, oy = self.mx, self.my
                if math.hypot(cx - ox - px, cy - oy - py) <= pr + 3:
                    self.open_settings()           # the + button was clicked
                    self.drag_ok = False           # ...so it isn't an eye drag
        self.drag_was_down = down
        return self.drag_ok

    def on_desktop(self):
        """Is the cursor over the desktop (or our preview window)?"""
        pt = wt.POINT()
        user32.GetCursorPos(ctypes.byref(pt))
        under = user32.GetAncestor(user32.WindowFromPoint(pt), 2)   # GA_ROOT
        return under == self.hwnd or class_name(under) in ("Progman", "WorkerW")

    def desktop_rclick(self):
        """True on the frame the right button is pressed over the desktop."""
        down = key_down(0x02)                        # VK_RBUTTON
        pressed = down and not getattr(self, "rdown", False)
        self.rdown = down
        return pressed and self.on_desktop()

    # --- drawing ----------------------------------------------------------------
    def present(self, codes, layer):
        dirty = np.nonzero(((codes != self.prev_codes) | (layer != self.prev_layer)).any(axis=1))[0]
        if len(dirty) == 0:
            return
        g = np.clip(codes[dirty].astype(np.int32) - 32, 0, GLYPHS - 1)
        tiles = self.tiles[np.minimum(layer[dirty], len(self.tiles) - 1), g]   # (k, cols, ch, cw, 4)
        self.cells[dirty] = tiles.transpose(0, 2, 1, 3, 4)
        np.copyto(self.prev_codes, codes)
        np.copyto(self.prev_layer, layer)
        top = self.y0 + int(dirty[0]) * self.ch
        bottom = self.y0 + (int(dirty[-1]) + 1) * self.ch
        dc = user32.GetDC(self.hwnd)
        gdi32.BitBlt(dc, 0, top, self.mw, bottom - top, self.frame.dc, 0, top, SRCCOPY)
        user32.ReleaseDC(self.hwnd, dc)

    def tick(self):
        """One frame. Returns seconds to wait before the next one."""
        if self.should_stop():
            self.quit()
            return 0
        now = time.perf_counter()
        dt = min(now - self.last, 0.1)
        self.last = now
        if not self.preview and self.frames > 0 and foreground_covers_screen():
            return 0.5                               # hidden: don't waste CPU
        self.check_theme_hotkey(now)
        if self.mode.startswith("beneath") and now - self.last_keep > 1.0:
            self.last_keep = now
            keep_beneath_desktop(self.hwnd)
        if self.preview:
            p = wt.POINT(0, 0)
            user32.ClientToScreen(self.hwnd, ctypes.byref(p))
            sx, sy = p.x, p.y
        else:
            sx, sy = self.mx, self.my
        state = self.brain.update(now, dt, self.renderer, sx, sy, self.mw, self.desktop_click())
        state["drag_on"] = self.desktop_drag()
        state["rclick"] = self.desktop_rclick()
        if self.gl:
            self.check_settings(now)
            g = self.eye.step(state)
            if self.settings.get("show_plus", True):
                px, py, pr = self.plus_geometry()
                cx, cy = cursor_pos()
                hot = math.hypot(cx - sx - px, cy - sy - py) <= pr + 3
                self.plus_hover += ((1.0 if hot else 0.0) - self.plus_hover) * (1 - math.exp(-dt * 14))
                g["plus"] = (float(px), float(py), float(pr), self.plus_hover)
            self.gl.draw(g, self.eye.S)
        else:
            self.present(*self.renderer.render(state))
        self.frames += 1
        return max(0.001, 1.0 / self.fps - (time.perf_counter() - now))

    def run(self):
        winmm.timeBeginPeriod(1)                     # accurate sleeps
        pacer = FramePacer()
        period = 1.0 / self.fps
        nxt = time.perf_counter()
        try:
            while self.running:
                self.pump()
                if not self.running or not user32.IsWindow(self.hwnd):
                    break
                wait = self.tick()
                now = time.perf_counter()
                if wait >= 0.4:                      # paused (covered by a window)
                    nxt = now + wait
                elif self.gl and self.gl.vsync:      # already waited for the refresh in draw()
                    nxt = now
                    continue
                else:                                # fixed schedule: steady frame rate
                    period = 1.0 / self.fps          # (the frame-rate setting can change live)
                    nxt += period
                    if nxt < now - period:
                        nxt = now
                pacer.wait_until(nxt, self.pump)
        finally:
            winmm.timeEndPeriod(1)
            self.running = False
            if self.gl:
                self.gl.close()
            else:
                self.frame.close()


# --------------------------------------------------------------- commands --
def startup_shortcut_path():
    return os.path.join(os.environ["APPDATA"], r"Microsoft\Windows\Start Menu\Programs\Startup",
                        "ASCII Eyes Wallpaper.lnk")


def install_startup():
    lnk = startup_shortcut_path()
    if FROZEN:
        target, arguments = sys.executable, ""
    else:
        target = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
        arguments = f'"{os.path.abspath(__file__)}"'
    ps = (f"$s=(New-Object -ComObject WScript.Shell).CreateShortcut('{lnk}');"
          f"$s.TargetPath='{target}';$s.Arguments='{arguments}';"
          f"$s.WorkingDirectory='{os.path.dirname(target)}';$s.Save()")
    subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True,
                   creationflags=0x08000000)       # no console flash
    print("Added to startup:", lnk)


def remove_startup():
    lnk = startup_shortcut_path()
    if os.path.exists(lnk):
        os.remove(lnk)
        print("Removed", lnk)
    else:
        print("No startup shortcut found.")


def signal_stop():
    h = kernel32.OpenEventW(0x0002, False, STOP_EVENT_NAME)  # EVENT_MODIFY_STATE
    if not h:
        print("ASCII Eyes is not running.")
        return
    kernel32.SetEvent(h)
    print("Stop signal sent.")


# ------------------------------------------------------------- settings UI --
SETTINGS_TITLE = "ASCII Eyes settings"


def run_settings():
    """The window the + button opens. Every change is saved at once and the
    running wallpaper picks it up live."""
    kernel32.CreateMutexW(None, False, "Local\\AsciiEyesSettings")
    if ctypes.get_last_error() == 183:              # already open: bring it forward
        h = user32.FindWindowW(None, SETTINGS_TITLE)
        if h:
            user32.ShowWindow(h, 9)                 # SW_RESTORE
            user32.SetForegroundWindow(h)
        return
    import tkinter as tk
    from tkinter import ttk, colorchooser

    BG, PANEL, FG, DIM, ACC = "#111214", "#1a1b1f", "#e8e8ea", "#8a8c93", "#d8d8dc"
    st = load_settings()
    theme_name = TO_GPU_THEME.get(load_theme(), load_theme())
    if theme_name not in GPU_THEMES:
        theme_name = GPU_THEME_ORDER[0]

    root = tk.Tk()
    root.title(SETTINGS_TITLE)
    root.configure(bg=BG)
    root.resizable(False, False)
    try:
        root.iconbitmap(sys.executable if FROZEN else os.path.join(os.path.dirname(os.path.abspath(__file__)), "eye.ico"))
    except tk.TclError:
        pass
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", background=BG, foreground=FG, fieldbackground=PANEL, bordercolor="#2a2b30",
                    lightcolor=PANEL, darkcolor=PANEL, troughcolor="#24252a", font=("Segoe UI", 10))
    style.configure("TLabel", background=BG, foreground=FG)
    style.configure("Dim.TLabel", foreground=DIM, font=("Segoe UI", 9))
    style.configure("Head.TLabel", foreground=FG, font=("Segoe UI Semibold", 11))
    style.configure("Title.TLabel", foreground=FG, font=("Segoe UI Semibold", 16))
    style.configure("TCheckbutton", background=BG, foreground=FG)
    style.map("TCheckbutton", background=[("active", BG)], indicatorcolor=[("selected", ACC), ("!selected", PANEL)])
    style.configure("TButton", background="#24252a", foreground=FG, padding=(10, 5), borderwidth=0)
    style.map("TButton", background=[("active", "#33343a")])
    style.configure("TCombobox", arrowcolor=FG, foreground=FG, padding=4)
    style.map("TCombobox", fieldbackground=[("readonly", PANEL)], foreground=[("readonly", FG)],
              selectbackground=[("readonly", PANEL)], selectforeground=[("readonly", FG)])
    root.option_add("*TCombobox*Listbox.background", PANEL)
    root.option_add("*TCombobox*Listbox.foreground", FG)
    style.configure("Horizontal.TScale", background=BG, troughcolor="#2a2b30", sliderthickness=14)

    pending = [None]

    def save(now=False):
        """Write the settings (debounced for sliders)."""
        if pending[0]:
            root.after_cancel(pending[0])
            pending[0] = None
        if now:
            save_settings(st)
        else:
            pending[0] = root.after(90, lambda: (save_settings(st), pending.__setitem__(0, None)))

    body = tk.Frame(root, bg=BG, padx=22, pady=18)
    body.pack(fill="both", expand=True)
    ttk.Label(body, text="ASCII Eyes", style="Title.TLabel").grid(row=0, column=0, columnspan=4, sticky="w")
    ttk.Label(body, text="Changes apply to the wallpaper straight away.", style="Dim.TLabel") \
        .grid(row=1, column=0, columnspan=4, sticky="w", pady=(0, 10))
    row = [2]

    def heading(text):
        ttk.Label(body, text=text, style="Head.TLabel").grid(row=row[0], column=0, columnspan=4, sticky="w", pady=(12, 4))
        row[0] += 1

    def labelled(text, widget, col=0):
        ttk.Label(body, text=text).grid(row=row[0], column=col, sticky="w", pady=3, padx=(0, 10))
        widget.grid(row=row[0], column=col + 1, sticky="we", pady=3, padx=(0, 16))

    # --- look ---------------------------------------------------------------
    heading("Look")
    theme_var = tk.StringVar(value=theme_name)
    theme_box = ttk.Combobox(body, textvariable=theme_var, values=GPU_THEME_ORDER, state="readonly", width=14)
    labelled("Theme", theme_box)
    pupil_var = tk.StringVar(value=PUPILS[0] if st["pupil"] is None else PUPILS[int(st["pupil"]) + 1])
    pupil_box = ttk.Combobox(body, textvariable=pupil_var, values=PUPILS, state="readonly", width=14)
    labelled("Pupil", pupil_box, 2)
    row[0] += 1
    mono_var = tk.BooleanVar(value=bool(effective_theme(theme_name, st).get("mono", 0)))
    hunter_var = tk.BooleanVar(value=bool(st["hunter"]))
    plus_var = tk.BooleanVar(value=bool(st["show_plus"]))
    ttk.Checkbutton(body, text="Black and white", variable=mono_var,
                    command=lambda: (st.__setitem__("mono", mono_var.get()), save(True))) \
        .grid(row=row[0], column=0, columnspan=2, sticky="w", pady=3)
    ttk.Checkbutton(body, text="Hunter eyes (off = classic wide eye)", variable=hunter_var,
                    command=lambda: (st.__setitem__("hunter", hunter_var.get()), save(True))) \
        .grid(row=row[0], column=2, columnspan=2, sticky="w", pady=3)
    row[0] += 1

    # --- colours ------------------------------------------------------------
    heading("Colours")
    swatches = {}

    def refresh_swatches():
        t = effective_theme(theme_var.get(), st)
        for key, sw in swatches.items():
            sw.configure(bg=t[key])

    def pick(key, label):
        t = effective_theme(theme_var.get(), st)
        _, hexv = colorchooser.askcolor(color=t[key], title=label, parent=root)
        if hexv:
            st["colors"][key] = hexv
            refresh_swatches()
            save(True)

    for i, (key, label) in enumerate(COLOR_KEYS):
        r, c = row[0] + i // 2, (i % 2) * 2
        sw = tk.Label(body, width=4, relief="flat", bd=0, cursor="hand2", highlightthickness=1,
                      highlightbackground="#3a3b40")
        sw.grid(row=r, column=c, sticky="w", pady=3)
        sw.bind("<Button-1>", lambda e, k=key, l=label: pick(k, l))
        lab = ttk.Label(body, text=label, cursor="hand2")
        lab.grid(row=r, column=c + 1, sticky="w", pady=3)
        lab.bind("<Button-1>", lambda e, k=key, l=label: pick(k, l))
        swatches[key] = sw
    row[0] += (len(COLOR_KEYS) + 1) // 2
    ttk.Label(body, text="Click a swatch to change it. In black and white the colours show as greys.",
              style="Dim.TLabel").grid(row=row[0], column=0, columnspan=4, sticky="w")
    row[0] += 1

    def reset_colours():
        st["colors"] = {}
        refresh_swatches()
        save(True)
    ttk.Button(body, text="Reset colours to theme", command=reset_colours) \
        .grid(row=row[0], column=0, columnspan=2, sticky="w", pady=(6, 0))
    row[0] += 1

    # --- motion ---------------------------------------------------------------
    heading("Size and motion")
    refresh_hz = refresh_rate()

    def slider(label, key, lo, hi, fmt, col=0, to_val=float, from_val=float):
        var = tk.DoubleVar(value=from_val(st[key]))
        val = ttk.Label(body, style="Dim.TLabel", width=15)

        def changed(_=None):
            v = to_val(var.get())
            st[key] = v
            val.configure(text=fmt(v))
            save()
        sc = ttk.Scale(body, from_=lo, to=hi, variable=var, command=changed, length=170)
        ttk.Label(body, text=label).grid(row=row[0], column=0, sticky="w", pady=4)
        sc.grid(row=row[0], column=1, columnspan=2, sticky="we", pady=4)
        val.grid(row=row[0], column=3, sticky="w", padx=(8, 0))
        val.configure(text=fmt(to_val(var.get())))
        row[0] += 1
        return var

    sliders = {
        "eye_scale": slider("Eye size", "eye_scale", 0.5, 1.8, lambda v: f"{v * 100:.0f}%",
                            to_val=lambda v: round(v, 2)),
        "vignette": slider("Vignette", "vignette", 0.0, 1.0, lambda v: f"{v * 100:.0f}%",
                           to_val=lambda v: round(v, 2)),
        "gaze_speed": slider("Follow speed", "gaze_speed", 5, 120, lambda v: f"{v:.0f}",
                             to_val=lambda v: round(v)),
        "fps": slider("Frame rate", "fps", 0, 240,
                      lambda v: f"{refresh_hz} (monitor)" if v < 20 else f"{v:.0f} fps",
                      to_val=lambda v: 0 if v < 20 else int(round(v / 5) * 5),
                      from_val=lambda v: float(v or 0)),
    }

    # --- code window ------------------------------------------------------------
    heading("Code window")
    code_var = tk.StringVar(value=str(st.get("code_window", "Off")).title())
    code_box = ttk.Combobox(body, textvariable=code_var, values=CODE_POSITIONS, state="readonly", width=14)
    labelled("Position", code_box)
    row[0] += 1

    def code_changed(_=None):
        st["code_window"] = code_var.get()
        save(True)
    code_box.bind("<<ComboboxSelected>>", code_changed)
    sliders["code_speed"] = slider("Scroll speed", "code_speed", 1, 40, lambda v: f"{v:.0f} lines/s",
                                   to_val=lambda v: round(v))
    ttk.Label(body, text="Types out this program's own source, faintly, like a terminal.",
              style="Dim.TLabel").grid(row=row[0], column=0, columnspan=4, sticky="w")
    row[0] += 1

    # --- eye shape / app ------------------------------------------------------
    heading("Eye shape")
    ttk.Label(body, text="Drag a lid or a corner of the eye on your desktop to reshape it.\n"
                         "Right-click the desktop to put it back.", style="Dim.TLabel") \
        .grid(row=row[0], column=0, columnspan=4, sticky="w")
    row[0] += 1

    def reset_shape():
        st["shape_reset"] = int(st.get("shape_reset", 0)) + 1
        forget_shape()
        save(True)
    ttk.Button(body, text="Reset eye shape", command=reset_shape) \
        .grid(row=row[0], column=0, columnspan=2, sticky="w", pady=(6, 0))
    row[0] += 1

    heading("App")
    startup_var = tk.BooleanVar(value=os.path.exists(startup_shortcut_path()))

    def toggle_startup():
        try:
            install_startup() if startup_var.get() else remove_startup()
        except Exception:
            startup_var.set(os.path.exists(startup_shortcut_path()))
    ttk.Checkbutton(body, text="Start with Windows", variable=startup_var, command=toggle_startup) \
        .grid(row=row[0], column=0, columnspan=2, sticky="w", pady=3)
    ttk.Checkbutton(body, text="Show the + button", variable=plus_var,
                    command=lambda: (st.__setitem__("show_plus", plus_var.get()), save(True))) \
        .grid(row=row[0], column=2, columnspan=2, sticky="w", pady=3)
    row[0] += 1

    def reset_all():
        keep = int(st.get("shape_reset", 0)) + 1
        st.clear()
        st.update(default_settings())
        st["shape_reset"] = keep
        forget_shape()
        theme_var.set(GPU_THEME_ORDER[0])
        save_theme(GPU_THEME_ORDER[0])
        pupil_var.set(PUPILS[0])
        mono_var.set(bool(GPU_THEMES[GPU_THEME_ORDER[0]].get("mono", 0)))
        hunter_var.set(bool(st["hunter"]))
        plus_var.set(True)
        code_var.set("Off")
        for key, var in sliders.items():
            var.set(float(st[key] or 0))
        refresh_swatches()
        save(True)

    btns = tk.Frame(body, bg=BG)
    btns.grid(row=row[0], column=0, columnspan=4, sticky="we", pady=(16, 0))
    ttk.Button(btns, text="Reset everything", command=reset_all).pack(side="left")
    ttk.Button(btns, text="Turn wallpaper off", command=signal_stop).pack(side="left", padx=8)
    ttk.Button(btns, text="Close", command=root.destroy).pack(side="right")

    def theme_changed(_=None):
        save_theme(theme_var.get())
        mono_var.set(bool(effective_theme(theme_var.get(), st).get("mono", 0)))
        refresh_swatches()

    def pupil_changed(_=None):
        i = PUPILS.index(pupil_var.get())
        st["pupil"] = None if i == 0 else i - 1
        save(True)
    theme_box.bind("<<ComboboxSelected>>", theme_changed)
    pupil_box.bind("<<ComboboxSelected>>", pupil_changed)
    refresh_swatches()

    root.update_idletasks()
    try:                                            # dark title bar to match
        hwnd = user32.GetParent(root.winfo_id()) or root.winfo_id()
        val = ctypes.c_int(1)
        ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(wt.HWND(hwnd), 20, ctypes.byref(val), 4)
        root.withdraw(); root.deiconify()           # repaint the frame
    except Exception:
        pass
    # open near the top-left, by the + button
    root.geometry(f"+{40}+{40}")
    root.lift()
    root.attributes("-topmost", True)
    root.after(300, lambda: root.attributes("-topmost", False))
    root.focus_force()
    root.mainloop()
    if pending[0]:
        save_settings(st)


def main():
    if sys.stdout is None:              # windowed .exe: give print() somewhere to go
        sys.stdout = sys.stderr = open(os.devnull, "w")
    ap = argparse.ArgumentParser(description="Live ASCII eyes wallpaper")
    ap.add_argument("--preview", action="store_true", help="run in a normal window")
    ap.add_argument("--stop", action="store_true", help="stop the running wallpaper")
    ap.add_argument("--theme", choices=sorted(set(THEME_ORDER) | set(GPU_THEMES)), help="eye theme (remembered for next time)")
    ap.add_argument("--settings", action="store_true", help="open the settings window")
    ap.add_argument("--install-startup", action="store_true")
    ap.add_argument("--remove-startup", action="store_true")
    args = ap.parse_args()

    if args.stop:
        return signal_stop()
    if args.settings:
        enable_dpi_awareness()
        return run_settings()
    if args.install_startup:
        return install_startup()
    if args.remove_startup:
        return remove_startup()

    enable_dpi_awareness()
    if not args.preview:
        kernel32.CreateMutexW(None, False, MUTEX_NAME)
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            print("ASCII Eyes is already running.")
            if FROZEN or sys.stdout.name == os.devnull:
                # double-clicked again: open the settings (it has "Turn wallpaper off")
                run_settings()
            return
    try:
        while True:
            theme = (args.theme or load_theme()).lower()
            if args.theme:
                save_theme(theme)
            app = App(preview=args.preview, theme=theme)
            print("ASCII Eyes running:", app.mode, "| theme:", theme,
                  "| Ctrl+Alt+Shift+T = next theme, Ctrl+Alt+Shift+Q = quit")
            app.run()
            if args.preview or app.exit_requested:
                break
            # window was destroyed from outside (e.g. explorer restarted):
            # wait a moment and attach again
            time.sleep(3)
    except KeyboardInterrupt:
        pass
    finally:
        if not args.preview:
            restore_desktop_wallpaper()
            refresh_wallpaper()


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:            # surface startup errors from the .exe
        if FROZEN:
            message_box(f"ASCII Eyes hit an error:\n\n{exc!r}", 0x10)
        raise
