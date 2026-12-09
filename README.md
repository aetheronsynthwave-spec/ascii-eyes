# ASCII Eyes

A live wallpaper for Windows: a huge eye drawn entirely in ASCII characters,
rendered **behind your desktop icons** (like Lively Wallpaper). It follows your
cursor, blinks, and can be grabbed and pulled around.

- **GPU renderer**: a GLSL fragment shader shades the eye per character cell and
  stamps a glyph from a font atlas. It runs at your monitor's refresh rate
  (about 1 ms a frame on a laptop RTX 4050). There's a numpy/GDI CPU fallback.
- **Hunter eyes**: a narrow almond opening with sharp corners and positive
  canthal tilt, a hooded lid, and a low, heavy brow.
- **Drag to morph**: click and drag on an empty part of the desktop to pull the
  eye around; let go and it wobbles back like jelly.
- **Black and white** (`noir` theme) with a dark vignette; other colour themes
  are included.
- Pauses while a maximised window covers the desktop.

## Run

Needs Windows 10/11, Python 3.8+ and numpy.

```powershell
pip install numpy
pythonw ascii_eyes.py              # run as the wallpaper
python ascii_eyes.py --preview     # run in a normal window for testing
python ascii_eyes.py --stop        # stop it
python ascii_eyes.py --install-startup   # start at sign-in
```

Hotkeys while running: **Ctrl+Alt+Shift+T** cycles themes, **Ctrl+Alt+Shift+Q** quits.

Settings (eye size, FPS, canthal tilt, vignette, `HUNTER_EYES`, `DRAG_TO_MORPH`,
`DRAG_RADIUS`, ...) are constants near the top of `ascii_eyes.py`.

## Build the .exe

```powershell
pip install pyinstaller numpy
python -m PyInstaller --noconfirm "ASCII Eyes.spec"
```

The single-file exe lands in `dist\ASCII Eyes.exe`.

## Credits

The `crimson` CPU theme is adapted from
[crimson-ascii-eye](https://github.com/Deathmetal-1/crimson-ascii-eye) (MIT); see
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
