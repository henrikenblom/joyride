from .cursor import ScreenPosition

GRID_LIMIT = 100
MAX_POINTS = 2500

Point = tuple[float, float]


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
