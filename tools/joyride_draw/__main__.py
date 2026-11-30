import argparse
import re
import sys
import time
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Callable

import serial

from .calibration import CalibrationError, DrawingArea, area_from_corners, load_area, place_in_area, save_area
from .completion import enable_line_editing
from .cursor import CaptureError, CursorError, ScreenPosition, capture_region, locate_cursor, wait_for_click
from .drawing import MAX_POINTS, begin_command, stroke_commands
from .keyboard import escape_listener
from .link import ReconnectingPort, StreamResult, find_joyride_port, query_status, send_line, stream_commands
from .imagegen import generate_strokes
from .palette import (Patch, detect_patches, lightness, load_palette, nearest_patch, relocate_palette, save_palette,
                      search_region)
from .trace import ColoredStroke, Stroke

DEFAULT_SIZE = 400
SERIAL_TIMEOUT_SECONDS = 30
STATUS_POLL_SECONDS = 0.2
DRAW_MODE_PROMPT = "Switch the joyride to Draw mode... (Esc to cancel)"
PLAY_PROMPT = "Press ▶ on the joyride to start drawing... (Esc to cancel)"
CANCELLED = "Cancelled"
ABORTED = "Aborted"
USAGE = "Commands: 'draw <thing>', 'size <width> <height>', 'calibrate', 'palette', 'quit'"
MIN_PALETTE_PATCHES = 2
PALETTE_NOT_FOUND = ("Couldn't find the palette's color patches. Click its top-left and bottom-right corners again. "
                     "If it keeps failing, allow your terminal under Screen Recording in System Settings > Privacy & Security.")
COMMAND_PATTERN = re.compile(r"^(?P<command>[A-Za-z]+)\s*:?\s*(?P<argument>.*)$")
QUIT_WORDS = {"quit", "exit"}
STREAM_MESSAGES = {StreamResult.DONE: "Done", StreamResult.ABORTED: "Aborted"}


@dataclass
class Session:
    port: object
    generate_drawing: Callable[[str, bool], list[ColoredStroke]] = generate_strokes
    locate_cursor: Callable[[], ScreenPosition] = locate_cursor
    wait_for_click: Callable[[], ScreenPosition] = wait_for_click
    save_area: Callable[[DrawingArea], None] = save_area
    sleep: Callable[[float], None] = time.sleep
    listen_for_escape: Callable[[], AbstractContextManager[Callable[[], bool]]] = escape_listener
    capture_region: Callable[[int, int, int, int], object] = capture_region
    save_palette: Callable[[list[Patch]], None] = save_palette
    size: tuple[int, int] | None = None
    area: DrawingArea | None = None
    palette: list[Patch] = field(default_factory=list)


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
    return ["PU", f"GO {patch.x - origin.x} {patch.y - origin.y}", "PD", "PU"]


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

    def finish(self) -> tuple[StreamResult, str, int]:
        if self.placement is None:
            return StreamResult.DONE, "", 0
        result, message = stream_commands(self.session.port, ["END"])
        return result, message, self.drawn_strokes


def draw_strokes(groups: list[ColorGroup], session: Session) -> tuple[StreamResult, str, int]:
    drawing_run = DrawingRun(session)
    for patch, strokes in groups:
        result, message, keep_going = drawing_run.draw_group(patch, strokes)
        if result != StreamResult.DONE:
            return result, message, drawing_run.drawn_strokes
        if not keep_going:
            break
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
    strokes = drawing.result()
    if not strokes:
        return "Couldn't trace a drawing from the image"
    result, message, _ = draw_strokes(color_groups(strokes, current_palette(session)), session)
    return STREAM_MESSAGES.get(result, f"Error: {message}")


def handle_draw(subject: str, session: Session) -> str:
    if not subject:
        return "Usage: draw <thing>"
    print(f"Drawing {subject}...{placement_hint(session)}")
    executor = ThreadPoolExecutor(max_workers=1)
    drawing = executor.submit(session.generate_drawing, subject, bool(session.palette))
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
    handlers = {"draw": handle_draw, "size": handle_size}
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
    run(Session(port=connect(arguments.port), area=load_area(), palette=load_palette()))


if __name__ == "__main__":
    main()
