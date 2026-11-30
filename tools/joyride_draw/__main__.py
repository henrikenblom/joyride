import argparse
import re
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Callable

import numpy as np
import serial

from .calibration import CalibrationError, DrawingArea, area_from_corners, load_area, place_in_area, save_area
from .completion import enable_line_editing
from .cursor import CaptureError, CursorError, ScreenPosition, capture_region, locate_cursor, wait_for_click
from .drawing import GRID_LIMIT, MAX_POINTS, begin_command, grid_scale, stroke_commands
from .keyboard import escape_listener
from .link import ReconnectingPort, StreamResult, find_joyride_port, query_status, send_line, stream_commands
from .filling import (BRUSH_KEY, BUCKET_KEY, click_commands, drawing_region, flooded_region, is_fillable_seed,
                      key_command, matches_source)
from .imagegen import Style, generate_drawing
from .mode import MODES, PLAIN, SKRIBBLIO, load_mode, save_mode
from .palette import (Patch, detect_patches, is_white, lab, lightness, load_palette, nearest_patch, relocate_palette, save_palette,
                      search_region)
from .trace import Color, ColoredStroke, Drawing, Fill, SourceImage, Stroke

DEFAULT_SIZE = 400
SERIAL_TIMEOUT_SECONDS = 30
STATUS_POLL_SECONDS = 0.2
DRAW_MODE_PROMPT = "Switch the joyride to Draw mode... (Esc to cancel)"
PLAY_PROMPT = "Press ▶ on the joyride to start drawing... (Esc to cancel)"
CANCELLED = "Cancelled"
ABORTED = "Aborted"
USAGE = "Commands: 'draw <thing>', 'size <width> <height>', 'calibrate', 'palette', 'mode plain|skribblio', 'quit'"
MIN_PALETTE_PATCHES = 2
MAX_REGION_SAMPLES = 4000
PALETTE_NOT_FOUND = ("Couldn't find the palette's color patches. Click its top-left and bottom-right corners again. "
                     "If it keeps failing, allow your terminal under Screen Recording in System Settings > Privacy & Security.")
COMMAND_PATTERN = re.compile(r"^(?P<command>[A-Za-z]+)\s*:?\s*(?P<argument>.*)$")
QUIT_WORDS = {"quit", "exit"}
STREAM_MESSAGES = {StreamResult.DONE: "Done", StreamResult.ABORTED: "Aborted"}


@dataclass
class Session:
    port: object
    generate_drawing: Callable[[str, Style, tuple[Color, ...]], Drawing] = generate_drawing
    locate_cursor: Callable[[], ScreenPosition] = locate_cursor
    wait_for_click: Callable[[], ScreenPosition] = wait_for_click
    save_area: Callable[[DrawingArea], None] = save_area
    sleep: Callable[[float], None] = time.sleep
    listen_for_escape: Callable[[], AbstractContextManager[Callable[[], bool]]] = escape_listener
    capture_region: Callable[[int, int, int, int], object] = capture_region
    save_palette: Callable[[list[Patch]], None] = save_palette
    save_mode: Callable[[str], None] = save_mode
    size: tuple[int, int] | None = None
    area: DrawingArea | None = None
    palette: list[Patch] = field(default_factory=list)
    mode: str = PLAIN


def handle_size(argument: str, session: Session) -> str:
    parts = argument.split()
    if len(parts) != 2 or not all(part.isdigit() and int(part) > 0 for part in parts):
        return "Usage: size: <width> <height>, e.g. size: 600 400"
    session.size = (int(parts[0]), int(parts[1]))
    return f"Size set to {session.size[0]} x {session.size[1]}"


def ask_for_corner(name: str, session: Session) -> ScreenPosition:
    print(f"Click the {name} corner of the drawing area...")
    return session.wait_for_click()


def handle_calibrate(session: Session) -> str:
    try:
        top_left = ask_for_corner("top-left", session)
        bottom_right = ask_for_corner("bottom-right", session)
        area = area_from_corners(top_left, bottom_right)
    except (CursorError, CalibrationError) as error:
        return str(error)
    session.area = area
    session.save_area(area)
    return f"Calibrated: {describe_area(area)}"


def handle_palette(session: Session) -> str:
    try:
        top_left = ask_for_corner("palette's top-left", session)
        bottom_right = ask_for_corner("palette's bottom-right", session)
        area = area_from_corners(top_left, bottom_right)
    except (CursorError, CalibrationError) as error:
        return str(error)
    try:
        image = session.capture_region(area.left, area.top, area.width, area.height)
    except CaptureError:
        return PALETTE_NOT_FOUND
    patches = detect_patches(image, area.left, area.top, area.width, area.height)
    if len(patches) < MIN_PALETTE_PATCHES:
        return PALETTE_NOT_FOUND
    session.palette = patches
    session.save_palette(patches)
    return f"Found {len(patches)} colors in the palette"


def place_drawing(session: Session) -> tuple[ScreenPosition, int, int]:
    if session.area is not None:
        return place_in_area(session.area, session.size)
    width, height = session.size or (DEFAULT_SIZE, DEFAULT_SIZE)
    return session.locate_cursor(), width, height


def placement_hint(session: Session) -> str:
    if session.area is not None:
        return ""
    return " place the cursor at the center of the drawing"


ColorGroup = tuple[Patch | None, list[Stroke]]


def color_groups(colored_strokes: list[ColoredStroke], patches: list[Patch]) -> list[ColorGroup]:
    groups: dict[Patch | None, list[Stroke]] = {}
    for color, stroke in colored_strokes:
        groups.setdefault(nearest_patch(color, patches), []).append(stroke)
    return sorted(groups.items(), key=lambda group: lightness(group[0].color) if group[0] else 0.0)


def patch_click_commands(patch: Patch, origin: ScreenPosition) -> list[str]:
    return click_commands(patch.x - origin.x, patch.y - origin.y)


FillTarget = tuple[Patch, Fill]


class DrawingRun:
    def __init__(self, session: Session):
        self.session = session
        self.placement = None
        self.drawn_points = 0
        self.drawn_strokes = 0

    def begin(self) -> tuple[StreamResult, str]:
        if self.placement is not None:
            return StreamResult.DONE, ""
        self.placement = place_drawing(self.session)
        return stream_commands(self.session.port, [begin_command(self.placement[0])])

    def select(self, patch: Patch | None) -> tuple[StreamResult, str]:
        if patch is None:
            return StreamResult.DONE, ""
        return stream_commands(self.session.port, patch_click_commands(patch, self.placement[0]))

    def draw_stroke(self, stroke: Stroke) -> tuple[StreamResult, str]:
        _, width, height = self.placement
        result, message = stream_commands(self.session.port, stroke_commands(stroke, width, height))
        if result == StreamResult.DONE:
            self.drawn_points += len(stroke)
            self.drawn_strokes += 1
        return result, message

    def draw_group(self, patch: Patch | None, strokes: list[Stroke]) -> tuple[StreamResult, str, bool]:
        for step in (self.begin, lambda: self.select(patch)):
            result, message = step()
            if result != StreamResult.DONE:
                return result, message, False
        for stroke in strokes:
            if self.drawn_points + len(stroke) > MAX_POINTS:
                return StreamResult.DONE, "", False
            result, message = self.draw_stroke(stroke)
            if result != StreamResult.DONE:
                return result, message, False
        return StreamResult.DONE, "", True

    def canvas_seed(self, fill: Fill, region: tuple[int, int, int, int], pixels_per_point: float) -> tuple[int, int]:
        origin, width, height = self.placement
        scale = grid_scale(width, height)
        return (round((origin.x + fill.point[0] * scale - region[0]) * pixels_per_point),
                round((origin.y + fill.point[1] * scale - region[1]) * pixels_per_point))

    def region_grid_points(self, region_mask: np.ndarray, region: tuple[int, int, int, int],
                           pixels_per_point: float) -> np.ndarray:
        origin, width, height = self.placement
        scale = grid_scale(width, height)
        rows, columns = np.nonzero(region_mask)
        step = max(1, len(rows) // MAX_REGION_SAMPLES)
        xs = (region[0] + columns[::step] / pixels_per_point - origin.x) / scale
        ys = (region[1] + rows[::step] / pixels_per_point - origin.y) / scale
        return np.column_stack([xs, ys])

    def fill_targets(self, fills: list[Fill], patches: list[Patch], source: SourceImage) -> list[FillTarget]:
        origin, width, height = self.placement
        region = drawing_region(origin.x, origin.y, GRID_LIMIT * grid_scale(width, height))
        try:
            canvas = np.asarray(self.session.capture_region(*region).convert("RGB"))
        except CaptureError:
            return []
        pixels_per_point = canvas.shape[1] / region[2]
        claimed = np.zeros(canvas.shape[:2], dtype=bool)
        targets = []
        for fill in fills:
            patch = nearest_patch(fill.color, patches)
            seed = self.canvas_seed(fill, region, pixels_per_point)
            if patch is None or not is_fillable_seed(canvas, seed) or claimed[seed[1], seed[0]]:
                continue
            region_mask = flooded_region(canvas, seed)
            colors = source.colors_at(self.region_grid_points(region_mask, region, pixels_per_point))
            if matches_source(colors, fill.color):
                claimed |= region_mask
                targets.append((patch, fill))
        return targets

    def fill_commands(self, targets: list[FillTarget]) -> list[str]:
        origin, width, height = self.placement
        scale = grid_scale(width, height)
        commands = [key_command(BUCKET_KEY)]
        for patch in dict.fromkeys(patch for patch, _ in targets):
            commands += patch_click_commands(patch, origin)
            for fill in [fill for target_patch, fill in targets if target_patch == patch]:
                commands += click_commands(round(fill.point[0] * scale), round(fill.point[1] * scale))
        return [*commands, key_command(BRUSH_KEY)]

    def fill(self, fills: list[Fill], patches: list[Patch], source: SourceImage | None) -> tuple[StreamResult, str]:
        if self.placement is None or not fills or source is None:
            return StreamResult.DONE, ""
        targets = self.fill_targets(fills, patches, source)
        if not targets:
            return StreamResult.DONE, ""
        return stream_commands(self.session.port, self.fill_commands(targets))

    def finish(self) -> tuple[StreamResult, str, int]:
        if self.placement is None:
            return StreamResult.DONE, "", 0
        result, message = stream_commands(self.session.port, ["END"])
        return result, message, self.drawn_strokes


def draw_strokes(groups: list[ColorGroup], session: Session, fills: list[Fill] = (),
                 patches: list[Patch] = (), source: SourceImage | None = None) -> tuple[StreamResult, str, int]:
    drawing_run = DrawingRun(session)
    for patch, strokes in groups:
        result, message, keep_going = drawing_run.draw_group(patch, strokes)
        if result != StreamResult.DONE:
            return result, message, drawing_run.drawn_strokes
        if not keep_going:
            break
    result, message = drawing_run.fill(list(fills), list(patches), source)
    if result != StreamResult.DONE:
        return result, message, drawing_run.drawn_strokes
    return drawing_run.finish()


class Announcer:
    def __init__(self):
        self.last_message = None

    def announce(self, message: str) -> None:
        if message != self.last_message:
            print(message)
            self.last_message = message


def wait_for_play(session: Session, escape_pressed: Callable[[], bool]) -> str | None:
    announcer = Announcer()
    armed = False
    while not escape_pressed():
        mode, state = query_status(session.port)
        if mode != "draw":
            armed = False
            announcer.announce(DRAW_MODE_PROMPT)
        elif not armed or state == "idle":
            send_line(session.port, "ARM")
            armed = True
            announcer.announce(PLAY_PROMPT)
        elif state == "started":
            return None
        elif state == "aborted":
            return ABORTED
        session.sleep(STATUS_POLL_SECONDS)
    if armed:
        send_line(session.port, "DISARM")
    return CANCELLED


def generation_failed(drawing: Future) -> bool:
    return drawing.done() and drawing.exception() is not None


def wait_for_generation(drawing: Future, escape_pressed: Callable[[], bool]) -> str | None:
    while not drawing.done():
        if escape_pressed():
            return CANCELLED
        wait([drawing], timeout=STATUS_POLL_SECONDS)
    if generation_failed(drawing):
        return str(drawing.exception())
    return None


def wait_for_drawing_and_play(drawing: Future, session: Session) -> str | None:
    with session.listen_for_escape() as escape_pressed:
        return wait_for_generation(drawing, escape_pressed) or wait_for_play(session, escape_pressed)


def current_palette(session: Session) -> list[Patch]:
    if not session.palette:
        return session.palette
    region = search_region(session.palette)
    try:
        image = session.capture_region(*region)
    except CaptureError:
        return session.palette
    return relocate_palette(session.palette, detect_patches(image, *region)) or session.palette


def draw_generated(drawing: Future, session: Session) -> str:
    stop_reason = wait_for_drawing_and_play(drawing, session)
    if stop_reason is not None:
        return stop_reason
    traced = drawing.result()
    if not traced.strokes:
        return "Couldn't trace a drawing from the image"
    patches = current_palette(session)
    fills = traced.fills if session.mode == SKRIBBLIO else []
    result, message, _ = draw_strokes(color_groups(traced.strokes, patches), session, fills, patches, traced.source)
    return STREAM_MESSAGES.get(result, f"Error: {message}")


def drawing_style(session: Session) -> Style:
    if not session.palette:
        return Style.LINES
    if session.mode == SKRIBBLIO:
        return Style.FILLED
    return Style.COLORED_LINES


def prompt_colors(session: Session) -> tuple[Color, ...]:
    return tuple(patch.color for patch in session.palette if not is_white(lab(patch.color)))


def handle_mode(argument: str, session: Session) -> str:
    mode = argument.lower()
    if mode not in MODES:
        return f"Usage: mode {'|'.join(MODES)}"
    session.mode = mode
    session.save_mode(mode)
    return f"Mode: {mode}"


def handle_draw(subject: str, session: Session) -> str:
    if not subject:
        return "Usage: draw <thing>"
    print(f"Drawing {subject}...{placement_hint(session)}")
    executor = ThreadPoolExecutor(max_workers=1)
    drawing = executor.submit(session.generate_drawing, subject, drawing_style(session), prompt_colors(session))
    executor.shutdown(wait=False)
    try:
        return draw_generated(drawing, session)
    except CursorError as cursor_error:
        return str(cursor_error)
    except (serial.SerialException, OSError) as connection_error:
        return f"Lost the connection to the joyride ({connection_error}). Is it plugged in?"


def handle_input(line: str, session: Session) -> str | None:
    text = line.strip()
    if text.lower() in QUIT_WORDS:
        return None
    match = COMMAND_PATTERN.match(text)
    command = match.group("command").lower() if match else ""
    argument = match.group("argument").strip() if match else ""
    if command == "calibrate" and not argument:
        return handle_calibrate(session)
    if command == "palette" and not argument:
        return handle_palette(session)
    handlers = {"draw": handle_draw, "size": handle_size, "mode": handle_mode}
    handler = handlers.get(command)
    if handler is None:
        return USAGE
    return handler(argument, session)


class JoyrideNotFoundError(serial.SerialException):
    pass


def port_opener(port_name: str | None) -> Callable[[], serial.Serial]:
    def open_port() -> serial.Serial:
        name = port_name or find_joyride_port()
        if name is None:
            raise JoyrideNotFoundError("couldn't find the joyride")
        return serial.Serial(name, 115200, timeout=SERIAL_TIMEOUT_SECONDS)

    return open_port


def connect(port_name: str | None) -> ReconnectingPort:
    try:
        return ReconnectingPort(port_opener(port_name))
    except serial.SerialException as error:
        sys.exit(f"Couldn't connect to the joyride ({error}). Is it plugged in? Use --port to choose a port.")


def describe_area(area: DrawingArea) -> str:
    return f"drawing area {area.width} x {area.height} at ({area.left}, {area.top})"


def run(session: Session) -> None:
    enable_line_editing()
    print(USAGE)
    if session.area is not None:
        print(f"Using saved calibration: {describe_area(session.area)}")
    if session.palette:
        print(f"Using saved palette: {len(session.palette)} colors")
    print(f"Mode: {session.mode}")
    while True:
        try:
            line = input("joyride> ")
        except EOFError:
            print()
            return
        message = handle_input(line, session)
        if message is None:
            return
        print(message)


def main() -> None:
    parser = argparse.ArgumentParser(description="Draw things with the joyride from Gemini-generated line art")
    parser.add_argument("--port", help="serial port of the joyride (default: auto-detect)")
    arguments = parser.parse_args()
    run(Session(port=connect(arguments.port), area=load_area(), palette=load_palette(), mode=load_mode()))


if __name__ == "__main__":
    main()
