from typing import Iterable, Iterator

from .cursor import ScreenPosition

GRID_LIMIT = 100
MAX_POINTS = 400

Point = tuple[float, float]


def clamp_to_grid(value: float) -> float:
    return max(-GRID_LIMIT, min(GRID_LIMIT, value))


def parse_point(token: str) -> Point | None:
    parts = token.split(",")
    if len(parts) != 2:
        return None
    try:
        return clamp_to_grid(float(parts[0])), clamp_to_grid(float(parts[1]))
    except ValueError:
        return None


def join_split_points(line: str) -> list[str]:
    return line.replace(", ", ",").split()


def parse_stroke_line(line: str) -> list[Point] | None:
    tokens = join_split_points(line.strip())
    points = [parse_point(token) for token in tokens]
    if not points or any(point is None for point in points):
        return None
    return points


def lines_from_chunks(chunks: Iterable[str]) -> Iterator[str]:
    pending = ""
    for chunk in chunks:
        pending += chunk
        *complete, pending = pending.split("\n")
        yield from complete
    if pending:
        yield pending


def strokes_from_chunks(chunks: Iterable[str]) -> Iterator[list[Point]]:
    for line in lines_from_chunks(chunks):
        stroke = parse_stroke_line(line)
        if stroke is not None:
            yield stroke


def format_point(command: str, point: Point, scale: float) -> str:
    return f"{command} {round(point[0] * scale)} {round(point[1] * scale)}"


def grid_scale(width: int, height: int) -> float:
    return min(width, height) / (2 * GRID_LIMIT)


def stroke_commands(stroke: list[Point], width: int, height: int) -> list[str]:
    scale = grid_scale(width, height)
    if len(stroke) == 1:
        return [format_point("DOT", stroke[0], scale)]
    lines = [format_point("GO", point, scale) for point in stroke]
    return ["PU", lines[0], "PD", *lines[1:], "PU"]


def begin_command(origin: ScreenPosition) -> str:
    return f"BEGIN {origin.x} {origin.y} {origin.width} {origin.height}"
