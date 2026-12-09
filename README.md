# ASCII Eyes

A live wallpaper for Windows: a huge eye drawn entirely in ASCII characters,
rendered **behind your desktop icons** (like Lively Wallpaper). It follows your
cursor, blinks, and can be grabbed and pulled around.

- **GPU renderer**: a GLSL fragment shader shades the eye per character cell and
  stamps a glyph from a font atlas. It runs at your monitor's refresh rate
  (about 1 ms a frame on a laptop RTX 4050). There's a numpy/GDI CPU fallback.
- **Hunter eyes**: a narrow almond opening with sharp corners and positive
  canthal tilt, a hooded lid, and a low, heavy brow.
- **Reshape it yourself**: grab the top or bottom lid anywhere along its edge
  and drag it, or grab a corner. Make the eye narrower (hunter), rounder (doe),
  wider, or more or less tilted. The shape
  sticks and is saved to `%APPDATA%\AsciiEyes\shape.json`. **Right-click** the
  desktop to reset it to the original.
- **Settings (+ button)**: click the **+** in the top-left corner of the desktop
  (or run the exe again while it's running) to open the settings window. It has:
  - theme, pupil shape, black and white, hunter or classic eye
  - every colour (background, skin, eye white, veins, iris, highlights...)
  - eye size, vignette, follow speed, frame rate
  - terminal-style code: its own source typed out line by line at about 20%
    opacity over the left, right or middle of the screen, or everywhere, with
    no window around it
  - reset eye shape, start with Windows, show or hide the +, turn it off

  Changes apply live and are saved in `%APPDATA%\AsciiEyes\settings.json`.
- **Black and white** (`noir` theme) with a dark vignette by default.
- Pauses while a maximised window covers the desktop.

## Run

Needs Windows 10/11, Python 3.8+ and numpy.

```powershell
pip install numpy
pythonw ascii_eyes.py              # run as the wallpaper
python ascii_eyes.py --preview     # run in a normal window for testing
python ascii_eyes.py --settings    # open the settings window
python ascii_eyes.py --stop        # stop it
python ascii_eyes.py --install-startup   # start at sign-in
```

Hotkeys while running: **Ctrl+Alt+Shift+T** cycles themes, **Ctrl+Alt+Shift+Q** quits.

Settings (eye size, FPS, canthal tilt, vignette, `HUNTER_EYES`, `EDIT_SHAPE`, ...) are constants near the top of `ascii_eyes.py`.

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
