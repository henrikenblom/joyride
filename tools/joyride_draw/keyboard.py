import select
import sys
import termios
import tty
from contextlib import contextmanager
from typing import Callable, Iterator

ESCAPE = "\x1b"


def read_pending_keys() -> str:
    keys = ""
    while select.select([sys.stdin], [], [], 0)[0]:
        keys += sys.stdin.read(1)
    return keys


@contextmanager
def escape_listener() -> Iterator[Callable[[], bool]]:
    if not sys.stdin.isatty():
        yield lambda: False
        return
    saved_settings = termios.tcgetattr(sys.stdin)
    try:
        tty.setcbreak(sys.stdin)
        yield lambda: ESCAPE in read_pending_keys()
    finally:
        termios.tcsetattr(sys.stdin, termios.TCSADRAIN, saved_settings)
