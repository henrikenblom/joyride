import json
from dataclasses import dataclass

from .cursor import ScreenPosition

GRID_LIMIT = 100
MAX_POINTS = 400

Point = tuple[float, float]


@dataclass(frozen=True)
class Drawing:
    strokes: list[list[Point]]
    dots: list[Point]


class DrawingFormatError(ValueError):
    pass


def extract_json_object(text: str) -> dict:
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end < start:
        raise DrawingFormatError("no JSON object found")
    try:
        parsed = json.loads(text[start:end + 1])
    except json.JSONDecodeError as error:
        raise DrawingFormatError(str(error)) from error
    if not isinstance(parsed, dict):
        raise DrawingFormatError("expected a JSON object")
    return parsed


def clamp_to_grid(value: float) -> float:
    return max(-GRID_LIMIT, min(GRID_LIMIT, value))


def parse_point(raw) -> Point:
    if not isinstance(raw, list) or len(raw) != 2 or not all(isinstance(v, (int, float)) for v in raw):
        raise DrawingFormatError(f"invalid point: {raw!r}")
    return clamp_to_grid(raw[0]), clamp_to_grid(raw[1])


def parse_point_list(raw) -> list[Point]:
    if not isinstance(raw, list):
        raise DrawingFormatError(f"expected a list, got {raw!r}")
    return [parse_point(point) for point in raw]


def count_points(drawing: Drawing) -> int:
    return sum(len(stroke) for stroke in drawing.strokes) + len(drawing.dots)


def parse_drawing(llm_text: str) -> Drawing:
    data = extract_json_object(llm_text)
    raw_strokes = data.get("strokes", [])
    if not isinstance(raw_strokes, list):
        raise DrawingFormatError("strokes must be a list")
    parsed_strokes = [parse_point_list(stroke) for stroke in raw_strokes]
    strokes = [stroke for stroke in parsed_strokes if len(stroke) > 1]
    single_points = [stroke[0] for stroke in parsed_strokes if len(stroke) == 1]
    drawing = Drawing(strokes=strokes, dots=single_points + parse_point_list(data.get("dots", [])))
    if count_points(drawing) == 0:
        raise DrawingFormatError("drawing is empty")
    if count_points(drawing) > MAX_POINTS:
        raise DrawingFormatError(f"drawing has more than {MAX_POINTS} points")
    return drawing


def all_points(drawing: Drawing) -> list[Point]:
    return [point for stroke in drawing.strokes for point in stroke] + list(drawing.dots)


def scale_factor(span: float, size: int) -> float:
    return size / span if span > 0 else float("inf")


def scale_drawing(drawing: Drawing, width: int, height: int) -> Drawing:
    points = all_points(drawing)
    min_x, max_x = min(x for x, _ in points), max(x for x, _ in points)
    min_y, max_y = min(y for _, y in points), max(y for _, y in points)
    factor = min(scale_factor(max_x - min_x, width), scale_factor(max_y - min_y, height))
    if factor == float("inf"):
        factor = 1.0
    center_x = (min_x + max_x) / 2
    center_y = (min_y + max_y) / 2

    def transform(point: Point) -> Point:
        return (point[0] - center_x) * factor, (point[1] - center_y) * factor

    return Drawing(
        strokes=[[transform(point) for point in stroke] for stroke in drawing.strokes],
        dots=[transform(point) for point in drawing.dots],
    )


def format_point(command: str, point: Point) -> str:
    return f"{command} {round(point[0])} {round(point[1])}"


def stroke_commands(stroke: list[Point]) -> list[str]:
    return ["PU", format_point("GO", stroke[0]), "PD"] + [format_point("GO", point) for point in stroke[1:]]


def begin_command(origin: ScreenPosition) -> str:
    return f"BEGIN {origin.x} {origin.y} {origin.width} {origin.height}"


def to_commands(drawing: Drawing, origin: ScreenPosition) -> list[str]:
    commands = [begin_command(origin)]
    for stroke in drawing.strokes:
        commands += stroke_commands(stroke)
    commands.append("PU")
    commands += [format_point("DOT", dot) for dot in drawing.dots]
    commands.append("END")
    return commands
