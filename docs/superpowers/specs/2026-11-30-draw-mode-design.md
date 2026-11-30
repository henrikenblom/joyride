# Draw mode — design

## Intent

A fun hardware gag for playing skribbl.io with co-workers: type `draw: balloon` on the computer, and the joyride takes over the mouse and draws a balloon on the skribbl canvas.

## Overview

Two parts:

1. **Firmware**: a new fifth mode, **Draw**, added to the existing mode cycle (Keyboard → Gamepad → Boot KB → Mouse → Draw). In Draw mode the joyride accepts line-based text commands over USB serial and executes them by moving the mouse and holding the left button.
2. **Prompting tool**: a Python script on the computer. The user types `draw: <thing>` or `size: <x> <y>`. The script asks an LLM (via the `claude` CLI) for a drawing, scales it, and streams commands to the joyride.

## Goals

- `draw: <subject>` produces a recognizable line drawing in skribbl.io.
- The drawing is centered on wherever the cursor is when the drawing starts.
- `size: X Y` sets the maximum drawing size (width X, height Y, in mouse units). It persists for the session.
- Pressing the joyride's **speed-down** button aborts a drawing in progress immediately.
- The serial protocol is human-readable, so commands can be typed by hand in a serial terminal for testing.

## Non-goals (v1)

- Absolute positioning or canvas calibration.
- Colors, brush sizes or fill (only skribbl's current tool and color).
- Picking up skribbl's word automatically.
- Persisting the size between script runs.
- LLM backends other than the `claude` CLI. Isolate the call so it can be swapped later.

## Anti-goals

- Never leave the left mouse button stuck down: not on abort, not on a mode switch, not when the serial connection drops.
- Don't break the existing four modes.

## Constraints and known facts

- Board: SparkFun Qwiic Micro (SAMD21E), Arduino framework, PlatformIO, HID-Project. All firmware is in `src/main.cpp`.
- Mouse output uses `BootMouse` (relative moves, ±127 per report). This is reused.
- `Serial` on the SAMD21 Arduino core is USB CDC, so it can run alongside the HID interfaces. **Verify early on hardware** that the composite device (keyboard, gamepad, boot mouse and CDC) enumerates on macOS. This is the **first step of the plan, a go/no-go gate**: if CDC alongside HID doesn't work, stop and come back to the user before building further. The likely fallback is RawHID, which would replace pyserial and the hand-typed serial terminal.
- The OS applies pointer acceleration to relative moves. Mitigation: move in small steps (small per-report deltas, which acceleration barely scales). The user may need to turn off pointer acceleration in macOS for accurate shapes. Measure this early on hardware.
- Button bits: speed up is bit 9, which is shared with `SWITCH3_MASK` (hold 2 s resets stats). Speed down is bit 10 and only used in Mouse mode. **Speed down is the abort button.**
- Mode is persisted in flash. If the saved mode is Draw, the board must start up into Draw correctly. (Draw needs `BootMouse` begun, which the non-boot-keyboard branch of `setup()` already does.)
- Code style follows the user's `CLAUDE.md`: small, well-named functions, no comments, const correctness, DRY.

## Approaches considered

1. **Coordinate commands, board tracks position (chosen).** The script sends `GO x y` etc. in mouse units relative to the drawing center. The board tracks the pen position and walks there in small steps. Errors don't accumulate between moves, and the protocol is hand-typeable.
2. **Turtle commands on the board** (`FD`, `RT`, heading in firmware). This is closest to Turtle Draw, but LLMs draw recognizable pictures worse with turn-and-go steps, and angle rounding accumulates. Rejected.
3. **Raw relative moves** (`MOVE dx dy`). The firmware is simplest, but abort and recovery are messier and all the logic sits on the host. Rejected.

## Serial protocol

Line-based ASCII, terminated by `\n` (tolerate `\r\n`), case-insensitive commands, at 115200 baud (the speed doesn't matter for USB CDC). The board answers **every** line with exactly one response line once that command has finished executing. The host waits for the response before sending the next line, which is the flow control.

| Command | Meaning |
|---|---|
| `BEGIN` | Start a drawing: the current cursor position becomes origin (0,0) and the pen is up. Clears any aborted state. |
| `PU` | Pen up (release the left button). |
| `PD` | Pen down (press the left button). |
| `GO x y` | Move the pen to (x, y) relative to the origin, in signed integer mouse units. With the pen down this draws a line. +x is right, +y is down (screen convention). |
| `DOT x y` | Pen up, go to (x, y), then pen down, a tiny wiggle so skribbl registers a dot, then pen up. |
| `END` | Pen up, then return to the origin. |

Responses:

- `ok`: the command finished.
- `err <reason>`: a malformed command, or not in Draw mode (`err not in draw mode`).
- `aborted`: the abort button was pressed. The in-flight command (if any) stops, the pen is lifted, and **every following command except `BEGIN` is answered with `aborted`** without executing.

When abort is pressed while idle, the board enters the aborted state too, so the next streamed command gets `aborted`.

### Firmware behavior

- The board tracks the current pen position as integers relative to the origin. `GO` walks from there to the target along a straight line in small steps (e.g. at most a few units per axis per report, on the existing 10 ms move interval). The builder tunes the step size and interval on hardware for accuracy vs. speed.
- During a long `GO`, the main loop must keep reading the buttons, so abort is checked between steps. Movement should be non-blocking: a state machine driven from `loop()`, consistent with how mouse mode works today.
- Leaving Draw mode (mode switch) releases the pen and resets drawing state.
- If no command arrives for a while with the pen down (e.g. 2 s), release the pen as a safety net against a dead host.
- Display: "Mode: Draw" plus a short state (idle / drawing / aborted). Keep the existing arrow and fire indicators and stats.
- Joystick input in Draw mode: ignored for movement. Fire, the double-taps and the like do nothing, so the user can't fight the drawing.

## Prompting tool

- Python 3 script, e.g. `tools/joyride_draw.py`, using `pyserial`. Interactive prompt loop.
- Serial port: auto-detect the joyride by USB VID/PID if possible, otherwise take a `--port` argument.
- Commands at the prompt:
  - `draw: <subject>`: generate and draw.
  - `size: X Y`: set the max width and height in mouse units. Default size is a builder's call (e.g. 200 200).
  - `quit` / Ctrl-D: exit.
- **LLM call**: one function that runs `claude -p "<prompt>"` via subprocess and returns text. The prompt asks for a line drawing of the subject as JSON: a list of strokes, each stroke a list of `[x, y]` points on a fixed grid from -100 to 100 (+y down), plus optional dots. It asks for a simple, recognizable, skribbl-style drawing with a bounded number of points (to keep drawing time reasonable). The script validates the JSON and retries once on a parse failure.
- **Scaling**: fit the grid drawing to `size` while preserving the aspect ratio, centered on the origin. Round to integers.
- **Streaming**: `BEGIN`, then for each stroke `PU`, `GO` to its first point, `PD`, `GO` through the rest; then the dots; then `END`. Send one line at a time and wait for a response. On `aborted`, stop and print "Aborted". On `err`, print it and stop.
- Before drawing, print "Drawing <subject>… place the cursor and wait" with a short countdown (e.g. 3 s), so the user can move the cursor to the canvas center and still have time to switch windows.

## Left to the builder

- Step size, move interval and dot wiggle, tuned on hardware.
- The idle pen-down safety timeout value.
- The exact LLM prompt wording and the max number of points.
- The default size.
- How the display state is rendered.
- Updating the README modes table and adding a Draw section.

## Revision: absolute positioning (2026-11-30)

Hardware testing showed that macOS pointer acceleration scales each relative report by its vector length. A diagonal step moves about 17% further than a straight one, so drawings drift (a triangle missed closing by 14 px). The user chose absolute positioning:

- **Draw mode uses HID-Project's `AbsoluteMouse`** (moves and the left button). Measured on macOS: absolute coordinates −32767..32767 map linearly onto the **main display only** (0,0 = its center, y down).
- **`BEGIN x y w h`** replaces `BEGIN`: the origin is screen point (x, y) on a main display of w × h points, top-left based. `GO`/`DOT` coordinates are now **screen points** relative to that origin. Everything else in the protocol is unchanged.
- The board converts each position to absolute HID units: `round(p * 65534 / extent) - 32767`, clamped to ±32767. It still walks lines in small steps with the settle pause at line ends, so apps that sample the mouse per frame keep corners.
- **The tool reads the cursor position and main display size** through macOS (`osascript` with JavaScript for Automation, `NSEvent.mouseLocation` and `NSScreen.mainScreen`, flipping y). It refuses with a clear message if the cursor isn't on the main display. `size:` is now in screen points, default 400 × 400.
