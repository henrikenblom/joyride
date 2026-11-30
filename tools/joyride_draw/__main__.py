import argparse
import re
import sys
import time
from contextlib import AbstractContextManager
from dataclasses import dataclass
from typing import Callable, Iterator

import serial

from .calibration import CalibrationError, DrawingArea, area_from_corners, load_area, place_in_area, save_area
from .cursor import CursorError, ScreenPosition, locate_cursor, wait_for_click
from .drawing import MAX_POINTS, begin_command, stroke_commands, strokes_from_chunks
from .keyboard import escape_listener
from .link import ReconnectingPort, StreamResult, find_joyride_port, query_status, send_line, stream_commands
from .llm import build_drawing_prompt, stream_llm

DEFAULT_SIZE = 400
SERIAL_TIMEOUT_SECONDS = 30
LLM_ATTEMPTS = 2
STATUS_POLL_SECONDS = 0.2
DRAW_MODE_PROMPT = "Switch the joyride to Draw mode... (Esc to cancel)"
PLAY_PROMPT = "Press ▶ on the joyride to start drawing... (Esc to cancel)"
CANCELLED = "Cancelled"
ABORTED = "Aborted"
USAGE = "Commands: 'draw <thing>', 'size <width> <height>', 'calibrate', 'quit'"
COMMAND_PATTERN = re.compile(r"^(?P<command>[A-Za-z]+)\s*:?\s*(?P<argument>.*)$")
QUIT_WORDS = {"quit", "exit"}
STREAM_MESSAGES = {StreamResult.DONE: "Done", StreamResult.ABORTED: "Aborted"}


@dataclass
class Session:
    port: object
    stream_llm: Callable[[str], Iterator[str]] = stream_llm
    locate_cursor: Callable[[], ScreenPosition] = locate_cursor
    wait_for_click: Callable[[], ScreenPosition] = wait_for_click
    save_area: Callable[[DrawingArea], None] = save_area
    sleep: Callable[[float], None] = time.sleep
    listen_for_escape: Callable[[], AbstractContextManager[Callable[[], bool]]] = escape_listener
    size: tuple[int, int] | None = None
    area: DrawingArea | None = None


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


def place_drawing(session: Session) -> tuple[ScreenPosition, int, int]:
    if session.area is not None:
        return place_in_area(session.area, session.size)
    width, height = session.size or (DEFAULT_SIZE, DEFAULT_SIZE)
    return session.locate_cursor(), width, height


def placement_hint(session: Session) -> str:
    if session.area is not None:
        return ""
    return " place the cursor at the center of the drawing"


def close_stream(chunks) -> None:
    close = getattr(chunks, "close", None)
    if close is not None:
        close()


def draw_strokes(strokes, session: Session) -> tuple[StreamResult, str, int]:
    drawn_points = 0
    drawn_strokes = 0
    placement = None
    for stroke in strokes:
        if drawn_points + len(stroke) > MAX_POINTS:
            break
        if placement is None:
            placement = place_drawing(session)
            result, message = stream_commands(session.port, [begin_command(placement[0])])
            if result != StreamResult.DONE:
                return result, message, drawn_strokes
        _, width, height = placement
        result, message = stream_commands(session.port, stroke_commands(stroke, width, height))
        if result != StreamResult.DONE:
            return result, message, drawn_strokes
        drawn_points += len(stroke)
        drawn_strokes += 1
    if placement is None:
        return StreamResult.DONE, "", 0
    result, message = stream_commands(session.port, ["END"])
    return result, message, drawn_strokes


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


def wait_then_draw(chunks, session: Session) -> tuple[StreamResult, str, int] | str:
    with session.listen_for_escape() as escape_pressed:
        stop_reason = wait_for_play(session, escape_pressed)
    if stop_reason is not None:
        return stop_reason
    return draw_strokes(strokes_from_chunks(chunks), session)


def draw_attempt(prompt: str, session: Session, first_attempt: bool) -> tuple[StreamResult, str, int] | str:
    chunks = session.stream_llm(prompt)
    try:
        if first_attempt:
            return wait_then_draw(chunks, session)
        return draw_strokes(strokes_from_chunks(chunks), session)
    finally:
        close_stream(chunks)


def handle_draw(subject: str, session: Session) -> str:
    if not subject:
        return "Usage: draw <thing>"
    print(f"Drawing {subject}...{placement_hint(session)}")
    prompt = build_drawing_prompt(subject)
    for attempt in range(LLM_ATTEMPTS):
        try:
            outcome = draw_attempt(prompt, session, first_attempt=attempt == 0)
        except FileNotFoundError as llm_error:
            return f"The claude CLI failed: {llm_error}"
        except CursorError as cursor_error:
            return str(cursor_error)
        except (serial.SerialException, OSError) as connection_error:
            return f"Lost the connection to the joyride ({connection_error}). Is it plugged in?"
        if isinstance(outcome, str):
            return outcome
        result, message, strokes = outcome
        if strokes or result != StreamResult.DONE:
            return STREAM_MESSAGES.get(result, f"Error: {message}")
    return "Couldn't get a usable drawing from the LLM"


def handle_input(line: str, session: Session) -> str | None:
    text = line.strip()
    if text.lower() in QUIT_WORDS:
        return None
    match = COMMAND_PATTERN.match(text)
    command = match.group("command").lower() if match else ""
    argument = match.group("argument").strip() if match else ""
    if command == "calibrate" and not argument:
        return handle_calibrate(session)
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
    print(USAGE)
    if session.area is not None:
        print(f"Using saved calibration: {describe_area(session.area)}")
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
    parser = argparse.ArgumentParser(description="Draw things with the joyride via the claude CLI")
    parser.add_argument("--port", help="serial port of the joyride (default: auto-detect)")
    arguments = parser.parse_args()
    run(Session(port=connect(arguments.port), area=load_area()))


if __name__ == "__main__":
    main()
