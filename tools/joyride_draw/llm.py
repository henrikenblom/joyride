import json
import subprocess
from pathlib import Path
from typing import Iterable, Iterator

from .drawing import GRID_LIMIT

PROMPT_TEMPLATE = """Draw "{subject}" as a line drawing for a game of skribbl.io.
Make it instantly recognizable, like a skilled player's drawing: a clear outline plus the few characteristic details that tell it apart from similar things. Prefer few, confident strokes over many small ones.

Reply with SVG shape elements only, one element per line, and nothing else: no <svg> wrapper, no markdown, no explanation.
The canvas is viewBox="-{limit} -{limit} {size} {size}": 0,0 is the center, x grows to the right, y grows downwards. Use most of the canvas.
Allowed elements: <path d="..."/> (M, L, H, V, C, S, Q, T, A, Z), <circle/>, <ellipse/>, <line/>, <polyline/>, <polygon/>, <rect/>. Strokes only, no fill, no transforms, no styling attributes.
Use curves (C, Q, A, circle, ellipse) for anything round. Use a circle with r="1" for a dot. Use at most {max_elements} elements. Draw the main outline first, then the details.
Every object's outline must be complete: trace all the way around it and close it with Z, so no edge is left open (a hat needs both sides down to its brim, a face needs both cheeks)."""

SYSTEM_PROMPT = "You are a skilled illustrator who draws simple, recognizable line art as SVG."
MAX_ELEMENTS = 80
LAST_REPLY_FILE = Path.home() / ".config" / "joyride" / "last_reply.svg"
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
    return PROMPT_TEMPLATE.format(subject=subject, limit=GRID_LIMIT, size=2 * GRID_LIMIT, max_elements=MAX_ELEMENTS)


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
        self.received: list[str] = []

    def __iter__(self) -> Iterator[str]:
        return self

    def __next__(self) -> str:
        text = next(self.deltas)
        self.received.append(text)
        return text

    def close(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
        self.process.wait()
        save_reply("".join(self.received))


def save_reply(reply: str) -> None:
    LAST_REPLY_FILE.parent.mkdir(parents=True, exist_ok=True)
    LAST_REPLY_FILE.write_text(reply)


def stream_llm(prompt: str) -> LlmStream:
    process = subprocess.Popen(
        ["claude", "-p", prompt, *FAST_CLI_OPTIONS],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        text=True,
    )
    return LlmStream(process)
