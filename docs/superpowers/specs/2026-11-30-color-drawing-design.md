# Color drawing — design

## Intent

Make the joyride's drawings colored, so they are quicker to guess in skribbl.io (and jspaint, used for testing). Both apps have a color palette; the tool learns where it is and which colors it has, and the board clicks a patch to pick a color before drawing the strokes in it.

## Goals

- `palette` command: click the palette's top-left and bottom-right corners; the tool finds every color patch and saves the result, like `calibrate`.
- Drawings use colored lines: each traced stroke is drawn in the palette color closest to its color in the generated image.
- Each color is selected once per drawing (strokes are grouped by color).
- Without a palette calibration, drawing works exactly as today (whatever color is selected).

## Non-goals

- Filled areas (bucket tool). Rejected for now: a region that isn't fully closed floods the canvas.
- Brush size, eraser, picking the pen tool.
- Per-app knowledge of palette layouts.

## Anti-goals

- Never click outside the palette rectangle or the drawing area.
- Don't spend extra Gemini calls: still exactly one call per `draw`.

## Approaches

1. **Screenshot and detect patches (chosen).** Capture the clicked rectangle with `screencapture`, find solid-color patches, record color and center. App-agnostic; needs Screen Recording permission once.
2. Click every patch. Simple but 20–30 clicks per calibration. Rejected.
3. Built-in layouts for jspaint and skribbl. Breaks when a site changes its palette. Rejected.

The user picked 1.

## Design

### Palette calibration (`palette`)

- Reuses `wait_for_click` for the two corners (main display only, same as `calibrate`).
- Captures the rectangle with `screencapture -x -R x,y,w,h <file>`. On Retina displays the image has more pixels than screen points; positions are scaled back by image width / rectangle width.
- Patch detection: group pixels into regions of nearly uniform color (8-connected, small color tolerance), keep regions that are big enough and roughly box-shaped, and drop regions touching the capture edge (likely partial). Each patch keeps its average color and its center in screen points.
- Fewer than two patches found → error asking to redo it (and mentioning the Screen Recording permission, since a denied capture returns a blank or wallpaper image).
- Saved to `~/.config/joyride/palette.json` and loaded at startup.

### Image and tracing

- With a palette saved, the Gemini prompt asks for line art with colored lines on white (no fills). Without one, it stays black and white.
- The ink mask becomes "not near-white" instead of "dark", so colored lines are traced too.
- Each stroke's color is the median of the original image's pixels under its skeleton path.
- The stroke color is matched to the nearest palette color in CIELAB space. White and near-white palette patches are excluded, since white is the background.

### Drawing

- Strokes are ordered by color group (darkest group first, so outlines lie under colored detail), keeping the nearest-neighbor order within each group.
- Before each group, the board clicks the patch: `PU`, `GO` to the patch center (relative to the drawing origin), `PD`, `PU`. No firmware change.
- The point budget (`MAX_POINTS`) and abort behavior are unchanged.

## Left to the builder

- Color tolerance, minimum patch size and shape test, tuned on screenshots of jspaint and skribbl.
- The exact prompt wording.
- Whether a short pause is needed after a palette click before drawing (browsers sampling the mouse).
