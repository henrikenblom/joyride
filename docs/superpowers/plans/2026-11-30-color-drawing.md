# Color Drawing Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Draw with colored lines by learning the paint app's palette from a screenshot and clicking a patch before each color group.

**Architecture:** A new `palette.py` detects patches in a captured image and matches colors (CIELAB). `trace.py` gains colored tracing. `__main__.py` gets a `palette` command and groups strokes by palette patch, clicking the patch with existing protocol commands.

**Tech Stack:** Python 3, pillow, numpy, scikit-image, macOS `screencapture`, pytest.

**Spec:** `docs/superpowers/specs/2026-11-30-color-drawing-design.md`

## Global Constraints

- Exactly one Gemini call per `draw`; tests never call Gemini (stub `generate_drawing`).
- No firmware change; a patch click is `PU`, `GO dx dy`, `PD`, `PU` relative to the drawing origin.
- Without a saved palette, behavior is unchanged (black-and-white prompt, no clicks).
- Palette file: `~/.config/joyride/palette.json`.
- User code style: no comments, small functions, descriptive names, no nested ternaries.

## Review Focus

- Retina capture: image pixels ≠ screen points; patch centers must be in screen points.
- Screen Recording denied: capture returns wallpaper/blank → must report "fewer than two patches" with a permission hint, not crash.
- Anti-aliased line edges: stroke color must come from line centers (skeleton), not edges, or lines turn grayish.
- Near-white palette patches must never be chosen.
- Abort mid-drawing still stops; palette clicks count as normal commands.

---

### Task 1: Palette detection, matching and storage

**Files:**
- Create: `tools/joyride_draw/palette.py`
- Test: `tools/joyride_draw/tests/test_palette.py`

**Interfaces:**
- Produces: `Patch(color: tuple[int,int,int], x: int, y: int)` (frozen dataclass, screen points); `detect_patches(image: Image.Image, left: int, top: int, width: int, height: int) -> list[Patch]`; `nearest_patch(color, patches) -> Patch | None`; `save_palette(patches, path=PALETTE_FILE)`; `load_palette(path=PALETTE_FILE) -> list[Patch]`.

- [ ] Step 1: tests — synthetic 2×4 grid of colored squares with 2 px gray borders on a gray background, rendered at 2× pixel density: 8 patches, centers in screen points (± 1), colors exact; partial patch touching the edge ignored; single-color image → `[]`; `nearest_patch` picks dark red for (200, 30, 30) over orange, never white, `None` for empty list; save/load round-trip.
- [ ] Step 2: run, expect import failure.
- [ ] Step 3: implement. Quantize image to buckets, label connected same-bucket regions (skimage `label`), keep regions with area ≥ 30 px, fill ratio ≥ 0.8 of bbox, aspect ≤ 3, not touching image edge; color = mean RGB; center scaled by `width / image.width`. Lab distance via `skimage.color.rgb2lab`; exclude patches with L* > 92.
- [ ] Step 4: run, expect PASS. Step 5: commit.

### Task 2: `palette` command and screen capture

**Files:**
- Modify: `tools/joyride_draw/__main__.py`, `tools/joyride_draw/cursor.py` (add `capture_region`)
- Test: `tools/joyride_draw/tests/test_main.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `capture_region(left, top, width, height) -> Image.Image` (runs `screencapture -x -R left,top,width,height <tmpfile>`); `Session.capture_region`, `Session.save_palette`, `Session.palette: list[Patch]`; `handle_palette(session) -> str`.

- [ ] Step 1: tests — `palette` with two fake clicks and a fake capture of the synthetic grid stores 8 patches, saves them, message names the count; capture with one color → message contains "Screen Recording" and palette unchanged; USAGE mentions `palette`.
- [ ] Step 2: run, expect FAIL. Step 3: implement (reuse `ask_for_corner`, `area_from_corners` for rectangle validation). Load palette at startup in `main`. Step 4: PASS. Step 5: commit.

### Task 3: Colored tracing

**Files:**
- Modify: `tools/joyride_draw/trace.py`
- Test: `tools/joyride_draw/tests/test_trace.py`

**Interfaces:**
- Produces: `ColoredStroke = tuple[tuple[int,int,int], Stroke]`; `image_to_colored_strokes(image) -> list[ColoredStroke]`. `image_to_strokes` keeps working (drops colors).

- [ ] Step 1: tests — red line and blue circle on white → two strokes with colors within 40 of pure red/blue; yellow line (light) is still traced; black-only image unchanged in stroke count vs `image_to_strokes`.
- [ ] Step 2: FAIL. Step 3: ink mask = distance from white > threshold (on the resized RGB image); color per path = median of resized-RGB pixels at the path's skeleton pixels. Step 4: PASS. Step 5: commit.

### Task 4: Color prompt, grouping and patch clicks

**Files:**
- Modify: `tools/joyride_draw/imagegen.py`, `tools/joyride_draw/__main__.py`
- Test: `tools/joyride_draw/tests/test_main.py`, `tools/joyride_draw/tests/test_imagegen.py`

**Interfaces:**
- Consumes: Tasks 1–3.
- Produces: `generate_strokes(subject, colored: bool) -> list[ColoredStroke]`; `Session.generate_drawing(subject, colored)`; `color_groups(colored_strokes, patches) -> list[tuple[Patch | None, list[Stroke]]]` (darkest patch first); `patch_click_commands(patch, origin) -> list[str]`.

- [ ] Step 1: tests — with palette: board receives `PU, GO <patch−origin>, PD, PU` once per color before that color's strokes, darkest group first; without palette: no clicks and `generate_drawing` called with `colored=False`; prompt for colored mentions colored lines and white background, black-and-white prompt unchanged; abort during a patch click returns "Aborted".
- [ ] Step 2: FAIL. Step 3: implement. Step 4: full suite PASS. Step 5: update README (palette section), commit.
