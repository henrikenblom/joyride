import json
import subprocess
from typing import Iterable, Iterator

from .drawing import GRID_LIMIT, MAX_POINTS

PROMPT_TEMPLATE = """Draw "{subject}" as a line drawing for a game of skribbl.io.
Make it instantly recognizable, like a skilled player's drawing: include the characteristic details that tell it apart from similar things.
Draw every curve smoothly, using enough points that circles and arcs look round rather than angular.

Coordinates are on a grid from -{limit} to {limit} on both axes, centered on 0,0. x grows to the right, y grows downwards. Use the whole grid.
Use at most {max_points} points in total.

Reply with only the strokes, one per line, and nothing else. Each line is a continuous pen line through its points, written as x,y x,y x,y
A line with a single point is a dot. Use whole numbers. Draw the main outline first, then the details.
Example of two strokes:
-50,0 0,-50 50,0
0,10"""

SYSTEM_PROMPT = "You draw line drawings as lists of coordinates."
FAST_CLI_OPTIONS = [
    "--tools", "",
    "--strict-mcp-config",
    "--no-session-persistence",
    "--system-prompt", SYSTEM_PROMPT,
    "--output-format", "stream-json",
    "--verbose",
    "--include-partial-messages",
    "--settings", json.dumps({"disableAllHooks": True}),
]


def build_drawing_prompt(subject: str) -> str:
    return PROMPT_TEMPLATE.format(subject=subject, limit=GRID_LIMIT, max_points=MAX_POINTS)


def text_delta(line: str) -> str | None:
    try:
        message = json.loads(line)
    except json.JSONDecodeError:
        return None
    if not isinstance(message, dict) or message.get("type") != "stream_event":
        return None
    delta = message.get("event", {}).get("delta", {})
    if delta.get("type") != "text_delta":
        return None
    return delta.get("text")


def text_deltas(lines: Iterable[str]) -> Iterator[str]:
    for line in lines:
        text = text_delta(line)
        if text:
            yield text


class LlmStream:
    def __init__(self, process: subprocess.Popen):
        self.process = process
        self.deltas = text_deltas(process.stdout)

    def __iter__(self) -> Iterator[str]:
        return self

    def __next__(self) -> str:
        return next(self.deltas)

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()


def stream_llm(prompt: str) -> LlmStream:
    process = subprocess.Popen(
        ["claude", "-p", prompt, *FAST_CLI_OPTIONS],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    return LlmStream(process)
