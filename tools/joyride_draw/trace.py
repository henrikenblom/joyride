import math

import numpy as np
from PIL import Image
from skimage.measure import label, regionprops
from skimage.morphology import dilation, disk, skeletonize

from .drawing import GRID_LIMIT, Point

WORK_SIZE = 1024
INK_DISTANCE_FROM_WHITE = 70
LINE_THICKENING = 1
MIN_INK_PIXELS = 40
DOT_MAX_SIZE = 40
MIN_STROKE_LENGTH = 12.0
SPUR_LENGTH = 6.0
SIMPLIFY_TOLERANCE = 2.0
NEIGHBOR_OFFSETS = [(-1, -1), (-1, 0), (-1, 1), (0, -1), (0, 1), (1, -1), (1, 0), (1, 1)]

Pixel = tuple[int, int]
Stroke = list[Point]
Color = tuple[int, int, int]
ColoredStroke = tuple[Color, Stroke]


def working_pixels(image: Image.Image) -> np.ndarray:
    rgb = image.convert("RGB")
    scale = WORK_SIZE / max(rgb.size)
    resized = rgb.resize((max(1, round(rgb.width * scale)), max(1, round(rgb.height * scale))), Image.LANCZOS)
    return np.asarray(resized)


def distance_from_white(pixels: np.ndarray) -> np.ndarray:
    return np.sqrt(((255 - pixels.astype(np.int32)) ** 2).sum(axis=2))


def ink_mask(pixels: np.ndarray) -> np.ndarray:
    return dilation(distance_from_white(pixels) > INK_DISTANCE_FROM_WHITE, disk(LINE_THICKENING))


class ColorSampler:
    def __init__(self, original: np.ndarray, working_width: int):
        self.original = original
        self.scale = original.shape[1] / working_width
        self.radius = math.ceil((LINE_THICKENING + 1) * self.scale)

    def darkest_near(self, pixel: Pixel) -> np.ndarray:
        row = int((pixel[0] + 0.5) * self.scale)
        column = int((pixel[1] + 0.5) * self.scale)
        window = self.original[max(0, row - self.radius):row + self.radius + 1,
                               max(0, column - self.radius):column + self.radius + 1].reshape(-1, 3)
        return window[window.astype(np.int32).sum(axis=1).argmin()]

    def line_color(self, coordinates: list[Pixel]) -> Color:
        samples = np.array([self.darkest_near(pixel) for pixel in coordinates])
        return tuple(int(value) for value in np.median(samples, axis=0))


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
    pruned = [path for path in paths if not is_spur(path, degrees)]
    return [path for path in chain_paths(pruned) if pixel_length(path) >= MIN_STROKE_LENGTH]


def paths_by_end(paths: list[list[Pixel]]) -> dict[Pixel, list[int]]:
    ends: dict[Pixel, list[int]] = {}
    for index, path in enumerate(paths):
        ends.setdefault(path[0], []).append(index)
        ends.setdefault(path[-1], []).append(index)
    return ends


def extend_chain(chain: list[Pixel], paths: list[list[Pixel]], ends: dict[Pixel, list[int]], used: set[int]) -> None:
    while True:
        options = [index for index in ends.get(chain[-1], []) if index not in used]
        if not options:
            return
        chosen = max(options, key=lambda index: pixel_length(paths[index]))
        used.add(chosen)
        path = paths[chosen]
        if path[0] != chain[-1]:
            path = path[::-1]
        chain.extend(path[1:])


def chain_paths(paths: list[list[Pixel]]) -> list[list[Pixel]]:
    ends = paths_by_end(paths)
    used: set[int] = set()
    chains = []
    for index in sorted(range(len(paths)), key=lambda index: -pixel_length(paths[index])):
        if index in used:
            continue
        used.add(index)
        chain = list(paths[index])
        extend_chain(chain, paths, ends, used)
        chain.reverse()
        extend_chain(chain, paths, ends, used)
        chains.append(chain)
    return chains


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


def component_strokes(pixels: np.ndarray, sampler: ColorSampler) -> list[ColoredStroke]:
    strokes = []
    labels = label(ink_mask(pixels), connectivity=2)
    for region in regionprops(labels):
        if region.area < MIN_INK_PIXELS:
            continue
        top, left, bottom, right = region.bbox
        if max(bottom - top, right - left) <= DOT_MAX_SIZE:
            row, column = region.centroid
            strokes.append((sampler.line_color([(round(row), round(column))]), [(column, row)]))
            continue
        skeleton = skeletonize(labels == region.label)
        for path in skeleton_paths(skeleton):
            points = [(float(column), float(row)) for row, column in path]
            strokes.append((sampler.line_color(path), simplify_loop(points, SIMPLIFY_TOLERANCE)))
    return strokes


def to_grid(strokes: list[ColoredStroke]) -> list[ColoredStroke]:
    points = [point for _, stroke in strokes for point in stroke]
    xs, ys = [x for x, _ in points], [y for _, y in points]
    center_x, center_y = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
    extent = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    scale = 2 * GRID_LIMIT / extent
    return [(color, [((x - center_x) * scale, (y - center_y) * scale) for x, y in stroke]) for color, stroke in strokes]


def nearest_start(stroke: Stroke, position: Point) -> Stroke:
    if math.dist(stroke[-1], position) < math.dist(stroke[0], position):
        return stroke[::-1]
    return stroke


def distance_to_ends(stroke: Stroke, position: Point) -> float:
    return min(math.dist(stroke[0], position), math.dist(stroke[-1], position))


def order_colored_strokes(strokes: list[ColoredStroke]) -> list[ColoredStroke]:
    if not strokes:
        return []
    ordered = [strokes[0]]
    remaining = list(strokes[1:])
    while remaining:
        position = ordered[-1][1][-1]
        closest = min(remaining, key=lambda colored: distance_to_ends(colored[1], position))
        remaining.remove(closest)
        ordered.append((closest[0], nearest_start(closest[1], position)))
    return ordered


def order_strokes(strokes: list[Stroke]) -> list[Stroke]:
    return [stroke for _, stroke in order_colored_strokes([((0, 0, 0), stroke) for stroke in strokes])]


def image_to_colored_strokes(image: Image.Image) -> list[ColoredStroke]:
    original = np.asarray(image.convert("RGB"))
    pixels = working_pixels(image)
    strokes = component_strokes(pixels, ColorSampler(original, pixels.shape[1]))
    if not strokes:
        return []
    return order_colored_strokes(to_grid(strokes))


def image_to_strokes(image: Image.Image) -> list[Stroke]:
    return [stroke for _, stroke in image_to_colored_strokes(image)]
