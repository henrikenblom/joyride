import math
import re
from typing import Iterable, Iterator

from .drawing import GRID_LIMIT, Point

CURVE_STEP = 6.0
MIN_CURVE_SEGMENTS = 2
MAX_CURVE_SEGMENTS = 24
MIN_LOOP_SEGMENTS = 16
MAX_LOOP_SEGMENTS = 48
DOT_RADIUS = 2.0

NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?"
ELEMENT_PATTERN = re.compile(r"<(path|circle|ellipse|line|rect|polyline|polygon)\b([^>]*)>")
ATTRIBUTE_PATTERN = re.compile(r"([\w-]+)\s*=\s*[\"']([^\"']*)[\"']")
PATH_TOKEN_PATTERN = re.compile(rf"[MmLlHhVvCcSsQqTtAaZz]|{NUMBER}")
NUMBER_PATTERN = re.compile(NUMBER)
PATH_ARGUMENT_COUNTS = {"M": 2, "L": 2, "H": 1, "V": 1, "C": 6, "S": 4, "Q": 4, "T": 2, "A": 7, "Z": 0}

Stroke = list[Point]


def clamp_point(point: Point) -> Point:
    return tuple(max(-GRID_LIMIT, min(GRID_LIMIT, value)) for value in point)


def distance(a: Point, b: Point) -> float:
    return math.hypot(b[0] - a[0], b[1] - a[1])


def polyline_length(points: list[Point]) -> float:
    return sum(distance(a, b) for a, b in zip(points, points[1:]))


def segment_count(length: float, minimum: int, maximum: int) -> int:
    return max(minimum, min(maximum, math.ceil(length / CURVE_STEP)))


def bezier_point(controls: list[Point], t: float) -> Point:
    points = controls
    while len(points) > 1:
        points = [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for a, b in zip(points, points[1:])]
    return points[0]


def flatten_bezier(controls: list[Point]) -> list[Point]:
    segments = segment_count(polyline_length(controls), MIN_CURVE_SEGMENTS, MAX_CURVE_SEGMENTS)
    return [bezier_point(controls, step / segments) for step in range(1, segments + 1)]


def reflect(control: Point, around: Point) -> Point:
    return 2 * around[0] - control[0], 2 * around[1] - control[1]


def vector_angle(ux: float, uy: float, vx: float, vy: float) -> float:
    return math.atan2(ux * vy - uy * vx, ux * vx + uy * vy)


def flatten_arc(start: Point, rx: float, ry: float, rotation_degrees: float,
                large_arc: bool, sweep: bool, end: Point) -> list[Point]:
    rx, ry = abs(rx), abs(ry)
    if rx == 0 or ry == 0 or start == end:
        return [end]
    phi = math.radians(rotation_degrees)
    cos_phi, sin_phi = math.cos(phi), math.sin(phi)
    half_dx, half_dy = (start[0] - end[0]) / 2, (start[1] - end[1]) / 2
    x1 = cos_phi * half_dx + sin_phi * half_dy
    y1 = -sin_phi * half_dx + cos_phi * half_dy
    radius_scale = math.sqrt(x1 ** 2 / rx ** 2 + y1 ** 2 / ry ** 2)
    if radius_scale > 1:
        rx, ry = rx * radius_scale, ry * radius_scale
    numerator = rx ** 2 * ry ** 2 - rx ** 2 * y1 ** 2 - ry ** 2 * x1 ** 2
    denominator = rx ** 2 * y1 ** 2 + ry ** 2 * x1 ** 2
    factor = math.sqrt(max(0.0, numerator / denominator))
    if large_arc == sweep:
        factor = -factor
    center_x1 = factor * rx * y1 / ry
    center_y1 = -factor * ry * x1 / rx
    center_x = cos_phi * center_x1 - sin_phi * center_y1 + (start[0] + end[0]) / 2
    center_y = sin_phi * center_x1 + cos_phi * center_y1 + (start[1] + end[1]) / 2
    start_angle = vector_angle(1, 0, (x1 - center_x1) / rx, (y1 - center_y1) / ry)
    sweep_angle = vector_angle((x1 - center_x1) / rx, (y1 - center_y1) / ry,
                               (-x1 - center_x1) / rx, (-y1 - center_y1) / ry)
    if not sweep and sweep_angle > 0:
        sweep_angle -= 2 * math.pi
    if sweep and sweep_angle < 0:
        sweep_angle += 2 * math.pi
    segments = segment_count(abs(sweep_angle) * max(rx, ry), MIN_CURVE_SEGMENTS, MAX_CURVE_SEGMENTS)

    def arc_point(angle: float) -> Point:
        x, y = rx * math.cos(angle), ry * math.sin(angle)
        return cos_phi * x - sin_phi * y + center_x, sin_phi * x + cos_phi * y + center_y

    points = [arc_point(start_angle + sweep_angle * step / segments) for step in range(1, segments)]
    return [*points, end]


class PathTracer:
    def __init__(self):
        self.strokes: list[Stroke] = []
        self.current: Point = (0.0, 0.0)
        self.subpath_start: Point = (0.0, 0.0)
        self.last_cubic_control: Point | None = None
        self.last_quadratic_control: Point | None = None

    def absolute(self, relative: bool, x: float, y: float) -> Point:
        if relative:
            return self.current[0] + x, self.current[1] + y
        return x, y

    def extend(self, points: list[Point]) -> None:
        self.strokes[-1].extend(points)
        self.current = points[-1]

    def move_to(self, point: Point) -> None:
        self.strokes.append([point])
        self.current = point
        self.subpath_start = point

    def run(self, command: str, args: list[float]) -> None:
        relative = command.islower()
        name = command.upper()
        if name == "M":
            self.move_to(self.absolute(relative, *args))
        elif not self.strokes:
            return
        elif name == "L":
            self.extend([self.absolute(relative, *args)])
        elif name == "H":
            x = self.current[0] + args[0] if relative else args[0]
            self.extend([(x, self.current[1])])
        elif name == "V":
            y = self.current[1] + args[0] if relative else args[0]
            self.extend([(self.current[0], y)])
        elif name == "C":
            self.cubic(self.absolute(relative, *args[0:2]), self.absolute(relative, *args[2:4]),
                       self.absolute(relative, *args[4:6]))
        elif name == "S":
            first = reflect(self.last_cubic_control, self.current) if self.last_cubic_control else self.current
            self.cubic(first, self.absolute(relative, *args[0:2]), self.absolute(relative, *args[2:4]))
        elif name == "Q":
            self.quadratic(self.absolute(relative, *args[0:2]), self.absolute(relative, *args[2:4]))
        elif name == "T":
            control = reflect(self.last_quadratic_control, self.current) if self.last_quadratic_control else self.current
            self.quadratic(control, self.absolute(relative, *args[0:2]))
        elif name == "A":
            end = self.absolute(relative, *args[5:7])
            self.extend(flatten_arc(self.current, args[0], args[1], args[2], args[3] != 0, args[4] != 0, end))
        elif name == "Z":
            self.extend([self.subpath_start])
        if name not in "CS":
            self.last_cubic_control = None
        if name not in "QT":
            self.last_quadratic_control = None

    def cubic(self, first: Point, second: Point, end: Point) -> None:
        self.extend(flatten_bezier([self.current, first, second, end]))
        self.last_cubic_control = second

    def quadratic(self, control: Point, end: Point) -> None:
        self.extend(flatten_bezier([self.current, control, end]))
        self.last_quadratic_control = control


def path_commands(data: str) -> Iterator[tuple[str, list[float]]]:
    tokens = PATH_TOKEN_PATTERN.findall(data)
    command = None
    index = 0
    while index < len(tokens):
        if tokens[index].isalpha():
            command = tokens[index]
            index += 1
            if command.upper() == "Z":
                yield command, []
                continue
        if command is None or command.upper() == "Z":
            return
        count = PATH_ARGUMENT_COUNTS[command.upper()]
        args = tokens[index:index + count]
        if len(args) < count or any(arg.isalpha() for arg in args):
            return
        yield command, [float(arg) for arg in args]
        index += count
        if command == "M":
            command = "L"
        elif command == "m":
            command = "l"


def path_strokes(attributes: dict[str, str]) -> list[Stroke]:
    tracer = PathTracer()
    for command, args in path_commands(attributes.get("d", "")):
        tracer.run(command, args)
    return [stroke for stroke in tracer.strokes if len(stroke) > 1]


def numbers(text: str) -> list[float]:
    return [float(value) for value in NUMBER_PATTERN.findall(text)]


def attribute_numbers(attributes: dict[str, str], *names: str) -> list[float] | None:
    values = [numbers(attributes.get(name, "")) for name in names]
    if any(len(value) != 1 for value in values):
        return None
    return [value[0] for value in values]


def ellipse_stroke(cx: float, cy: float, rx: float, ry: float) -> list[Stroke]:
    if max(rx, ry) <= DOT_RADIUS:
        return [[(cx, cy)]]
    segments = segment_count(2 * math.pi * max(rx, ry), MIN_LOOP_SEGMENTS, MAX_LOOP_SEGMENTS)
    angles = [2 * math.pi * step / segments for step in range(segments)]
    loop = [(cx + rx * math.cos(angle), cy + ry * math.sin(angle)) for angle in angles]
    return [[*loop, loop[0]]]


def circle_strokes(attributes: dict[str, str]) -> list[Stroke]:
    values = attribute_numbers(attributes, "cx", "cy", "r")
    return ellipse_stroke(values[0], values[1], values[2], values[2]) if values else []


def ellipse_strokes(attributes: dict[str, str]) -> list[Stroke]:
    values = attribute_numbers(attributes, "cx", "cy", "rx", "ry")
    return ellipse_stroke(*values) if values else []


def line_strokes(attributes: dict[str, str]) -> list[Stroke]:
    values = attribute_numbers(attributes, "x1", "y1", "x2", "y2")
    return [[(values[0], values[1]), (values[2], values[3])]] if values else []


def rect_strokes(attributes: dict[str, str]) -> list[Stroke]:
    values = attribute_numbers(attributes, "x", "y", "width", "height")
    if not values:
        return []
    x, y, width, height = values
    return [[(x, y), (x + width, y), (x + width, y + height), (x, y + height), (x, y)]]


def point_list(attributes: dict[str, str]) -> list[Point]:
    values = numbers(attributes.get("points", ""))
    return list(zip(values[0::2], values[1::2]))


def polyline_strokes(attributes: dict[str, str]) -> list[Stroke]:
    points = point_list(attributes)
    return [points] if len(points) > 1 else []


def polygon_strokes(attributes: dict[str, str]) -> list[Stroke]:
    points = point_list(attributes)
    return [[*points, points[0]]] if len(points) > 1 else []


ELEMENT_TRACERS = {
    "path": path_strokes,
    "circle": circle_strokes,
    "ellipse": ellipse_strokes,
    "line": line_strokes,
    "rect": rect_strokes,
    "polyline": polyline_strokes,
    "polygon": polygon_strokes,
}


def element_strokes(match: re.Match) -> list[Stroke]:
    attributes = dict(ATTRIBUTE_PATTERN.findall(match.group(2)))
    strokes = ELEMENT_TRACERS[match.group(1)](attributes)
    return [[clamp_point(point) for point in stroke] for stroke in strokes]


def strokes_from_svg_line(text: str) -> list[Stroke]:
    return [stroke for match in ELEMENT_PATTERN.finditer(text) for stroke in element_strokes(match)]


def strokes_from_svg_chunks(chunks: Iterable[str]) -> Iterator[Stroke]:
    pending = ""
    for chunk in chunks:
        pending += chunk
        while match := ELEMENT_PATTERN.search(pending):
            yield from element_strokes(match)
            pending = pending[match.end():]
