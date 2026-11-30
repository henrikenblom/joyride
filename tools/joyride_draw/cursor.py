import subprocess
from dataclasses import dataclass

CURSOR_SCRIPT = (
    "ObjC.import('AppKit');"
    "var cursor = $.NSEvent.mouseLocation;"
    "var screen = $.NSScreen.screens.objectAtIndex(0).frame;"
    "[cursor.x, cursor.y, screen.size.width, screen.size.height].join(',')"
)
OFF_SCREEN_MESSAGE = "Move the cursor to the main display. The joyride can only draw there."


@dataclass(frozen=True)
class ScreenPosition:
    x: int
    y: int
    width: int
    height: int


class CursorError(RuntimeError):
    pass


def is_on_screen(x: float, y: float, width: float, height: float) -> bool:
    return 0 <= x <= width and 0 <= y <= height


def parse_cursor_reply(reply: str) -> ScreenPosition:
    try:
        x, y, width, height = (float(value) for value in reply.strip().split(","))
    except ValueError as error:
        raise CursorError(f"Couldn't read the cursor position: {reply.strip()}") from error
    if not is_on_screen(x, y, width, height):
        raise CursorError(OFF_SCREEN_MESSAGE)
    return ScreenPosition(x=round(x), y=round(height - y), width=round(width), height=round(height))


def locate_cursor() -> ScreenPosition:
    completed = subprocess.run(["osascript", "-l", "JavaScript", "-e", CURSOR_SCRIPT], capture_output=True, text=True)
    return parse_cursor_reply(completed.stdout or completed.stderr)
