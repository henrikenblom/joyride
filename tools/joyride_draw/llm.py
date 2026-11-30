import subprocess

from .drawing import GRID_LIMIT, MAX_POINTS

PROMPT_TEMPLATE = """Draw "{subject}" as a simple line drawing for a game of skribbl.io.
Make it instantly recognizable, like a skilled player's drawing: include the characteristic details that tell it apart from similar things.
Draw every curve smoothly, using enough points that circles and arcs look round rather than angular.

Coordinates are on a grid from -{limit} to {limit} on both axes. x grows to the right, y grows downwards.
Use at most {max_points} points in total.

Reply with only a JSON object, no other text, in this shape:
{{"strokes": [[[x, y], [x, y], ...], ...], "dots": [[x, y], ...]}}
Each stroke is a continuous pen line through its points. "dots" are single points, like eyes. Use whole numbers."""


def build_drawing_prompt(subject: str) -> str:
    return PROMPT_TEMPLATE.format(subject=subject, limit=GRID_LIMIT, max_points=MAX_POINTS)


SYSTEM_PROMPT = "You draw line drawings as JSON."
FAST_CLI_OPTIONS = [
    "--tools", "",
    "--strict-mcp-config",
    "--no-session-persistence",
    "--system-prompt", SYSTEM_PROMPT,
]


def ask_llm(prompt: str) -> str:
    completed = subprocess.run(["claude", "-p", prompt, *FAST_CLI_OPTIONS], capture_output=True, text=True, check=True)
    return completed.stdout
