import math

import numpy as np
from PIL import Image
from skimage.measure import label, regionprops
from skimage.morphology import dilation, disk, skeletonize

from .drawing import GRID_LIMIT, Point

WORK_SIZE = 512
INK_THRESHOLD = 160
LINE_THICKENING = 2
MIN_INK_PIXELS = 30
DOT_MAX_SIZE = 22
MIN_STROKE_LENGTH = 6.0
SPUR_LENGTH = 16.0
SIMPLIFY_TOLERANCE = 1.2
NEIGHBOR_OFFSETS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]

Pixel = tuple[int, int]
Stroke = list[Point]


def ink_mask(image: Image.Image) -> np.ndarray:
    gray = image.convert("L")
    scale = WORK_SIZE / max(gray.size)
    resized = gray.resize((max(1, round(gray.width * scale)), max(1, round(gray.height * scale))), Image.LANCZOS)
    return dilation(np.asarray(resized) < INK_THRESHOLD, disk(LINE_THICKENING))


def neighbors(pixel: Pixel, pixels: set[Pixel]) -> list[Pixel]:
    row, column = pixel
    return [(row + dr, column + dc) for dr, dc in NEIGHBOR_OFFSETS if (row + dr, column + dc) in pixels]


def edge(a: Pixel, b: Pixel) -> frozenset:
    return frozenset((a, b))


def walk(start: Pixel, first_step: Pixel, pixels: set[Pixel], nodes: set[Pixel], visited: set) -> list[Pixel]:
    path = [start, first_step]
    visited.add(edge(start, first_step))
    while path[-1] not in nodes:
        options = [pixel for pixel in neighbors(path[-1], pixels) if edge(path[-1], pixel) not in visited]
        if not options:
            break
        visited.add(edge(path[-1], options[0]))
        path.append(options[0])
        if path[-1] == start:
            break
    return path


def pixel_length(path: list[Pixel]) -> float:
    return sum(math.dist(a, b) for a, b in zip(path, path[1:]))


def is_spur(path: list[Pixel], degrees: dict[Pixel, int]) -> bool:
    ends = (degrees[path[0]], degrees[path[-1]])
    return 1 in ends and max(ends) >= 3 and pixel_length(path) < SPUR_LENGTH


def skeleton_paths(skeleton: np.ndarray) -> list[list[Pixel]]:
    pixels = set(zip(*np.nonzero(skeleton)))
    degrees = {pixel: len(neighbors(pixel, pixels)) for pixel in pixels}
    nodes = {pixel for pixel, degree in degrees.items() if degree != 2}
    visited: set = set()
    paths = []
    for node in sorted(nodes):
        for step in neighbors(node, pixels):
            if edge(node, step) not in visited:
                paths.append(walk(node, step, pixels, nodes, visited))
    for pixel in sorted(pixels):
        for step in neighbors(pixel, pixels):
            if edge(pixel, step) not in visited:
                paths.append(walk(pixel, step, pixels, nodes | {pixel}, visited))
    return [path for path in paths if pixel_length(path) >= MIN_STROKE_LENGTH and not is_spur(path, degrees)]


def point_line_distance(point: Point, start: Point, end: Point) -> float:
    length = math.dist(start, end)
    if length == 0:
        return math.dist(point, start)
    cross = (end[0] - start[0]) * (start[1] - point[1]) - (start[0] - point[0]) * (end[1] - start[1])
    return abs(cross) / length


def simplify(points: list[Point], tolerance: float) -> list[Point]:
    if len(points) < 3:
        return list(points)
    distances = [point_line_distance(point, points[0], points[-1]) for point in points[1:-1]]
    farthest = max(range(len(distances)), key=distances.__getitem__) + 1
    if distances[farthest - 1] <= tolerance:
        return [points[0], points[-1]]
    return simplify(points[:farthest + 1], tolerance)[:-1] + simplify(points[farthest:], tolerance)


def simplify_loop(points: list[Point], tolerance: float) -> list[Point]:
    if len(points) < 4 or points[0] != points[-1]:
        return simplify(points, tolerance)
    middle = len(points) // 2
    return simplify(points[:middle + 1], tolerance)[:-1] + simplify(points[middle:], tolerance)


def component_strokes(mask: np.ndarray) -> list[Stroke]:
    strokes = []
    labels = label(mask, connectivity=2)
    for region in regionprops(labels):
        if region.area < MIN_INK_PIXELS:
            continue
        top, left, bottom, right = region.bbox
        if max(bottom - top, right - left) <= DOT_MAX_SIZE:
            row, column = region.centroid
            strokes.append([(column, row)])
            continue
        skeleton = skeletonize(labels == region.label)
        for path in skeleton_paths(skeleton):
            points = [(float(column), float(row)) for row, column in path]
            strokes.append(simplify_loop(points, SIMPLIFY_TOLERANCE))
    return strokes


def to_grid(strokes: list[Stroke]) -> list[Stroke]:
    points = [point for stroke in strokes for point in stroke]
    xs, ys = [x for x, _ in points], [y for _, y in points]
    center_x, center_y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    extent = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    scale = 2 * GRID_LIMIT / extent
    return [[((x - center_x) * scale, (y - center_y) * scale) for x, y in stroke] for stroke in strokes]


def nearest_start(stroke: Stroke, position: Point) -> Stroke:
    if math.dist(stroke[-1], position) < math.dist(stroke[0], position):
        return stroke[::-1]
    return stroke


def order_strokes(strokes: list[Stroke]) -> list[Stroke]:
    if not strokes:
        return []
    ordered = [strokes[0]]
    remaining = list(strokes[1:])
    while remaining:
        position = ordered[-1][-1]
        closest = min(remaining, key=lambda stroke: min(math.dist(stroke[0], position), math.dist(stroke[-1], position)))
        remaining.remove(closest)
        ordered.append(nearest_start(closest, position))
    return ordered


def image_to_strokes(image: Image.Image) -> list[Stroke]:
    strokes = component_strokes(ink_mask(image))
    if not strokes:
        return []
    return order_strokes(to_grid(strokes))
