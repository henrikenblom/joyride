import argparse
import subprocess
import sys
from dataclasses import dataclass
from typing import Callable

from .calibration import CalibrationError, DrawingArea, area_from_corners, place_in_area
from .cursor import CursorError, ScreenPosition, locate_cursor, wait_for_click
from .drawing import DrawingFormatError, parse_drawing, scale_drawing, to_commands
from .link import StreamResult, find_joyride_port, stream_commands
from .llm import ask_llm, build_drawing_prompt

DEFAULT_SIZE = 400
SERIAL_TIMEOUT_SECONDS = 30
LLM_ATTEMPTS = 2
USAGE = "Commands: 'draw: <thing>', 'size: <width> <height>', 'calibrate', 'quit'"
QUIT_WORDS = {"quit", "exit"}
STREAM_MESSAGES = {StreamResult.DONE: "Done", StreamResult.ABORTED: "Aborted"}


@dataclass
class Session:
    port: object
    ask_llm: Callable[[str], str] = ask_llm
    locate_cursor: Callable[[], ScreenPosition] = locate_cursor
    wait_for_click: Callable[[], ScreenPosition] = wait_for_click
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
    return f"Calibrated: drawing area {area.width} x {area.height} at ({area.left}, {area.top})"


def place_drawing(session: Session) -> tuple[ScreenPosition, int, int]:
    if session.area is not None:
        return place_in_area(session.area, session.size)
    width, height = session.size or (DEFAULT_SIZE, DEFAULT_SIZE)
    return session.locate_cursor(), width, height


def request_drawing(subject: str, session: Session):
    prompt = build_drawing_prompt(subject)
    last_error = None
    for _ in range(LLM_ATTEMPTS):
        try:
            return parse_drawing(session.ask_llm(prompt)), None
        except DrawingFormatError as error:
            last_error = error
    return None, f"Couldn't get a usable drawing from the LLM: {last_error}"


def placement_hint(session: Session) -> str:
    if session.area is not None:
        return ""
    return " place the cursor at the center of the drawing"


def handle_draw(subject: str, session: Session) -> str:
    if not subject:
        return "Usage: draw: <thing>"
    print(f"Asking the LLM for {subject}...{placement_hint(session)}")
    try:
        drawing, error = request_drawing(subject, session)
    except (subprocess.CalledProcessError, FileNotFoundError) as llm_error:
        return f"The claude CLI failed: {llm_error}"
    if error:
        return error
    try:
        origin, width, height = place_drawing(session)
    except CursorError as cursor_error:
        return str(cursor_error)
    commands = to_commands(scale_drawing(drawing, width, height), origin)
    print(f"Drawing {subject}...")
    result, message = stream_commands(session.port, commands)
    return STREAM_MESSAGES.get(result, f"Error: {message}")


def handle_input(line: str, session: Session) -> str | None:
    text = line.strip()
    if text.lower() in QUIT_WORDS:
        return None
    command, separator, argument = text.partition(":")
    if text.lower() == "calibrate":
        return handle_calibrate(session)
    handlers = {"draw": handle_draw, "size": handle_size}
    handler = handlers.get(command.strip().lower())
    if handler is None or not separator:
        return USAGE
    return handler(argument.strip(), session)


def open_port(port_name: str | None):
    import serial

    name = port_name or find_joyride_port()
    if name is None:
        sys.exit("Couldn't find the joyride. Is it plugged in? Use --port to choose a port.")
    return serial.Serial(name, 115200, timeout=SERIAL_TIMEOUT_SECONDS)


def run(session: Session) -> None:
    print(USAGE)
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
    run(Session(port=open_port(arguments.port)))


if __name__ == "__main__":
    main()
