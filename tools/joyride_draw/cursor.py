import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from PIL import Image

REPORT_CURSOR = (
    "var cursor = $.NSEvent.mouseLocation;"
    "var screen = $.NSScreen.screens.objectAtIndex(0).frame;"
    "[cursor.x, cursor.y, screen.size.width, screen.size.height].join(',')"
)
CURSOR_SCRIPT = "ObjC.import('AppKit');" + REPORT_CURSOR
CLICK_SCRIPT = (
    "ObjC.import('AppKit');"
    "while (($.NSEvent.pressedMouseButtons & 1) === 0) { delay(0.02); }"
    "while (($.NSEvent.pressedMouseButtons & 1) !== 0) { delay(0.02); }"
    + REPORT_CURSOR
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


def run_cursor_script(script: str) -> ScreenPosition:
    completed = subprocess.run(["osascript", "-l", "JavaScript", "-e", script], capture_output=True, text=True)
    return parse_cursor_reply(completed.stdout or completed.stderr)


def locate_cursor() -> ScreenPosition:
    return run_cursor_script(CURSOR_SCRIPT)


def wait_for_click() -> ScreenPosition:
    return run_cursor_script(CLICK_SCRIPT)


class CaptureError(Exception):
    pass


def capture_region(left: int, top: int, width: int, height: int) -> Image.Image:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "region.png"
        try:
            subprocess.run(["screencapture", "-x", "-R", f"{left},{top},{width},{height}", str(path)], check=True)
            with Image.open(path) as image:
                return image.convert("RGB")
        except (subprocess.CalledProcessError, OSError) as capture_error:
            raise CaptureError(str(capture_error)) from capture_error
