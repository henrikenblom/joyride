import argparse
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Callable

from .drawing import DrawingFormatError, parse_drawing, scale_drawing, to_commands
from .link import StreamResult, find_joyride_port, stream_commands
from .llm import ask_llm, build_drawing_prompt

DEFAULT_SIZE = 600
COUNTDOWN_SECONDS = 3
SERIAL_TIMEOUT_SECONDS = 30
LLM_ATTEMPTS = 2
USAGE = "Commands: 'draw: <thing>', 'size: <width> <height>', 'quit'"
QUIT_WORDS = {"quit", "exit"}
STREAM_MESSAGES = {StreamResult.DONE: "Done", StreamResult.ABORTED: "Aborted"}


def countdown() -> None:
    for remaining in range(COUNTDOWN_SECONDS, 0, -1):
        print(f"  {remaining}...")
        time.sleep(1)


@dataclass
class Session:
    port: object
    ask_llm: Callable[[str], str] = ask_llm
    countdown: Callable[[], None] = countdown
    width: int = DEFAULT_SIZE
    height: int = DEFAULT_SIZE


def handle_size(argument: str, session: Session) -> str:
    parts = argument.split()
    if len(parts) != 2 or not all(part.isdigit() and int(part) > 0 for part in parts):
        return "Usage: size: <width> <height>, e.g. size: 600 400"
    session.width, session.height = int(parts[0]), int(parts[1])
    return f"Size set to {session.width} x {session.height}"


def request_drawing(subject: str, session: Session):
    prompt = build_drawing_prompt(subject)
    last_error = None
    for _ in range(LLM_ATTEMPTS):
        try:
            return parse_drawing(session.ask_llm(prompt)), None
        except DrawingFormatError as error:
            last_error = error
    return None, f"Couldn't get a usable drawing from the LLM: {last_error}"


def handle_draw(subject: str, session: Session) -> str:
    if not subject:
        return "Usage: draw: <thing>"
    print(f"Asking the LLM for {subject}...")
    try:
        drawing, error = request_drawing(subject, session)
    except (subprocess.CalledProcessError, FileNotFoundError) as llm_error:
        return f"The claude CLI failed: {llm_error}"
    if error:
        return error
    commands = to_commands(scale_drawing(drawing, session.width, session.height))
    print(f"Drawing {subject}... place the cursor at the center")
    session.countdown()
    result, message = stream_commands(session.port, commands)
    return STREAM_MESSAGES.get(result, f"Error: {message}")


def handle_input(line: str, session: Session) -> str | None:
    text = line.strip()
    if text.lower() in QUIT_WORDS:
        return None
    command, separator, argument = text.partition(":")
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
