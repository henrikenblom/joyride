# OneFlower Joyride

<p align="center">
  <img src="hardware/images/joyride-case.png" alt="The Joyride in its case" width="45%">
  <img src="hardware/images/joyride-pcb.png" alt="The Joyride circuit board" width="45%">
</p>

The OneFlower Joyride is a small hardware adapter that brings classic DE-9 joysticks to modern computers. Plug a joystick into the Joyride and it shows up over USB as a keyboard, gamepad or mouse. It can also take over the mouse and draw pictures by itself, for example in a game of skribbl.io.

The project has three parts:

- **Hardware**: a custom circuit board and case, designed in Fusion 360.
- **Firmware**: PlatformIO/Arduino code for the board, in `src/` and `lib/`.
- **Prompting tool**: a Python tool for Draw mode, in `tools/joyride_draw/`.

## Hardware

The design files are Fusion 360 archives: the circuit board is in [`hardware/Joyride.f3z`](hardware/Joyride.f3z) and the case in [`hardware/Joyride_case.f3z`](hardware/Joyride_case.f3z).

| Part | Role |
|------|------|
| SAMD21E microcontroller (U2) | Runs the firmware and talks USB to the computer. The firmware builds for the SparkFun Qwiic Micro (SAMD21E) board definition. |
| PCA9555 I/O expander (U3) | Reads the joystick port and the buttons. I²C address `0x20`. |
| DE-9 joystick port | Connects the joystick: four directions and fire. |
| 128 × 32 SSD1306 OLED (J2) | Shows the mode, joystick input, stats and drawing state. I²C address `0x3C`. |
| Three buttons | Left: mode switch. Middle: speed down (and abort in Draw mode). Right: speed up (and ▶ start in Draw mode). |
| RST button | Resets the microcontroller. |
| PWR and STAT LEDs | Power and status. |
| 10-pin debug header | For programming the board with a J-Link. |

## Firmware

Build and upload with [PlatformIO](https://platformio.org/) and a J-Link connected to the debug header:

```
pio run -e sparkfun_qwiic_micro_samd21e -t upload
```

The build turns `resources/logo.bmp` into `src/logo.h`, the boot logo on the display. Uploading erases the saved settings, so the Joyride starts in Keyboard mode afterwards.

The drawing logic in `lib/DrawProtocol` is plain C++ with host tests:

```
pio test -e native
```

## Modes

Press the mode switch to cycle through the modes. The selected mode is shown on the display and persists between restarts.

| Mode     | Directions             | Fire        | Double-tap up | Double-tap down |
|----------|------------------------|-------------|---------------|-----------------|
| Keyboard | Arrow keys             | Space       | E             | Q               |
| Gamepad  | X/Y axes               | Button 1    | Button 2      | Button 3        |
| Boot KB  | Arrow keys (boot protocol) | Space   | E             | Q               |
| Mouse    | Relative pointer movement | Left click | Right click | Middle click    |
| Draw     | Ignored                | Ignored     | Ignored       | Ignored         |

### Mouse

Holding a direction moves the pointer continuously, starting slowly and accelerating the longer it is held. Diagonals are supported, and changing or adding a direction while one is held keeps the current speed. The speed only resets once all directions have been released for longer than a short grace period (250 ms), so quick direction changes stay accelerated.

The two buttons next to the mode switch adjust the overall pointer speed (levels 1–9, default 5) while in mouse mode. The current level is shown next to the mode name and persists between restarts.

The mouse is exposed as its own USB HID interface, since some hosts (e.g. macOS) ignore pointer reports that share an interface with a gamepad.

### Draw

In Draw mode the joyride draws by itself. It takes over the mouse and executes drawing commands sent over its USB serial port. It positions the pointer absolutely, so drawings aren't distorted by pointer acceleration. On macOS, absolute positioning only reaches the **main display**, so draw there. The joystick is ignored, so you can't fight the drawing. Press the **speed down** button to abort a drawing in progress. The display shows the drawing state (Idle, Drawing or Aborted) and, while drawing, a stop symbol above the abort button. Incoming commands wake the display.

#### Prompting tool

The prompting tool asks Gemini (`gemini-3.1-flash-lite-image`) for a black-and-white line drawing, traces the lines into strokes, and draws them. Generating an image takes about 4 seconds and costs about $0.034 on a paid Gemini API account (the free tier doesn't include image models). Put your API key in `~/.config/joyride/gemini_api_key` (or set `GEMINI_API_KEY`). Every generated image is cached in `~/.config/joyride/cache/`, keyed by the prompt (case and extra spaces in the subject don't matter), so drawing the same thing again is instant and free; delete the folder to clear it. The last image used is also saved in `~/.config/joyride/last_image.png`:

```
python3 -m venv .venv
.venv/bin/pip install -r tools/joyride_draw/requirements.txt
.venv/bin/python -m tools.joyride_draw [--port /dev/cu.usbmodemXXXX]
```

```
joyride> calibrate
joyride> draw balloon
```

After `draw <thing>`, the tool starts generating the image right away (one Gemini call per `draw`, never retried). If the joyride isn't in Draw mode, it asks you to switch. Then it asks you to press the **▶ (speed up)** button on the joyride. A play symbol is shown above it. This gives you time to click into the right window while the image is being generated. Press Esc (the call is still billed) in the tool or the abort button on the joyride to cancel.

`size <width> <height>` sets the maximum drawing size in screen points (default 400 × 400 when not calibrated).

`calibrate` asks you to click the top-left and then the bottom-right corner of the drawing area (e.g. the skribbl canvas). After that, drawings are centered in that area and scaled to fit it, with a small margin, and the cursor position no longer matters. `size` still caps the drawing if it's smaller than the area. The calibration is saved in `~/.config/joyride/calibration.json` and reused the next time you start the tool; run `calibrate` again to change it. After `draw <thing>`, place the cursor where the center of the drawing should be before pressing ▶.

`palette` adds color. Click the top-left and then the bottom-right corner of the paint program's color palette (skribbl.io and jspaint both have one). The tool takes a screenshot of that area, finds the color patches and saves them in `~/.config/joyride/palette.json`. The first time, macOS asks you to allow your terminal under Screen Recording. With a palette saved, Gemini draws colored lines, each stroke is matched to the closest palette color, and the joyride clicks each color's patch once before drawing its strokes, darkest color first. Without a palette, drawings use whatever color is selected.

#### Serial protocol

Commands are line-based and case-insensitive. Every line gets exactly one response, sent once the command has finished: `ok`, `err <reason>` or `aborted`. Coordinates are screen points relative to the origin given to `BEGIN`; +x is right, +y is down.

| Command   | Meaning |
|-----------|---------|
| `BEGIN x y w h` | Start a drawing with its origin at screen point (x, y) on a main display of w × h points, with the pen up. Clears an abort. |
| `PU`/`PD` | Pen up / pen down (releases / holds the left mouse button) |
| `GO x y`  | Move to (x, y), drawing a line if the pen is down |
| `DOT x y` | Draw a dot at (x, y) |
| `END`     | Pen up and return to the start position |
| `ARM`     | Wait for the ▶ button. The status becomes `ready`, then `started` once ▶ is pressed. Clears an abort. |
| `DISARM`  | Stop waiting for ▶ |
| `STATUS`  | Answers `<mode> <state>`, e.g. `draw ready`, in every mode. States: idle, ready, started, drawing, aborted. |
| `ID`      | Answers `joyride`, in every mode. The prompting tool uses this to find the joyride among serial ports. |

After an abort, every command except `BEGIN` is answered with `aborted`. The pen is released automatically if no command arrives for 2 seconds.
