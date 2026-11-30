import math
from dataclasses import dataclass

import numpy as np
from PIL import Image
from skimage.measure import label, regionprops
from scipy.ndimage import binary_erosion, binary_opening, distance_transform_edt
from skimage.morphology import dilation, disk, skeletonize

from .drawing import GRID_LIMIT, Point

WORK_SIZE = 1024
INK_DISTANCE_FROM_WHITE = 70
LINE_THICKENING = 1
FILL_RADIUS = 14
DARK_BRIGHTNESS = 45
BRIGHTNESS_WEIGHTS = np.array([0.299, 0.587, 0.114])
FILL_COLOR_DEPTH = 4
FILL_DISTANCE_FROM_WHITE = 25
FILL_PIECE_RADIUS = 4
MIN_FILL_PIXELS = 400
MIN_FILL_DEPTH = 7.5
COLOR_EDGE_STEP = 60
COLOR_EDGE_SPAN = 3
MIN_COLOR_RUN = 10
DARK_BLOB_RADIUS = 7
MIN_DARK_BLOB_PIXELS = 150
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


@dataclass(frozen=True)
class Fill:
    color: Color
    point: Point
    area: float


class SourceImage:
    def __init__(self, pixels: np.ndarray, transform: "GridTransform"):
        self.pixels = pixels
        self.transform = transform

    def colors_at(self, grid_points: np.ndarray) -> np.ndarray:
        columns = np.round(grid_points[:, 0] / self.transform.scale + self.transform.center_x).astype(int)
        rows = np.round(grid_points[:, 1] / self.transform.scale + self.transform.center_y).astype(int)
        inside = (rows >= 0) & (rows < self.pixels.shape[0]) & (columns >= 0) & (columns < self.pixels.shape[1])
        colors = np.full((len(grid_points), 3), 255, dtype=np.uint8)
        colors[inside] = self.pixels[rows[inside], columns[inside]]
        return colors


@dataclass(frozen=True)
class Drawing:
    strokes: list[ColoredStroke]
    fills: list[Fill]
    source: SourceImage | None = None


def is_dark(pixels: np.ndarray) -> np.ndarray:
    return pixels.astype(np.float64) @ BRIGHTNESS_WEIGHTS < DARK_BRIGHTNESS


def working_pixels(image: Image.Image) -> np.ndarray:
    rgb = image.convert("RGB")
    scale = WORK_SIZE / max(rgb.size)
    resized = rgb.resize((max(1, round(rgb.width * scale)), max(1, round(rgb.height * scale))), Image.LANCZOS)
    return np.asarray(resized)


def distance_from_white(pixels: np.ndarray) -> np.ndarray:
    return np.sqrt(((255 - pixels.astype(np.int32)) ** 2).sum(axis=2))


def ink_mask(pixels: np.ndarray) -> np.ndarray:
    return dilation(distance_from_white(pixels) > INK_DISTANCE_FROM_WHITE, disk(LINE_THICKENING))


def filled_areas(mask: np.ndarray) -> np.ndarray:
    return binary_opening(mask, structure=disk(FILL_RADIUS))


def outline(areas: np.ndarray) -> np.ndarray:
    return dilation(areas & ~binary_erosion(areas, structure=disk(1)), disk(LINE_THICKENING))


def dark_blobs(pixels: np.ndarray) -> np.ndarray:
    return binary_opening(is_dark(pixels), structure=disk(DARK_BLOB_RADIUS))


def dark_details(pixels: np.ndarray) -> np.ndarray:
    dark = dilation(is_dark(pixels), disk(LINE_THICKENING))
    return (dark & ~dark_blobs(pixels)) | outline(dark_blobs(pixels))


def color_edges(pixels: np.ndarray) -> np.ndarray:
    values = pixels.astype(np.int32)
    edges = np.zeros(pixels.shape[:2], dtype=bool)
    span = COLOR_EDGE_SPAN
    edges[:, span:] |= np.abs(values[:, span:] - values[:, :-span]).max(axis=2) > COLOR_EDGE_STEP
    edges[span:, :] |= np.abs(values[span:] - values[:-span]).max(axis=2) > COLOR_EDGE_STEP
    return dilation(edges & ink_mask(pixels), disk(LINE_THICKENING))


def tracing_mask(pixels: np.ndarray) -> np.ndarray:
    mask = ink_mask(pixels)
    areas = filled_areas(mask)
    return (mask & ~areas) | outline(areas) | dark_details(pixels) | (areas & color_edges(pixels))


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
    labels = label(tracing_mask(pixels), connectivity=2)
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
            for piece in darkness_pieces(path, sampler):
                points = [(float(column), float(row)) for row, column in piece]
                strokes.append((sampler.line_color(piece), simplify_loop(points, SIMPLIFY_TOLERANCE)))
    return strokes


def darkness_flags(path: list[Pixel], sampler: ColorSampler) -> list[bool]:
    flags = [bool(is_dark(sampler.darkest_near(pixel))) for pixel in path]
    runs = run_bounds(flags)
    for start, end in runs:
        if end - start < MIN_COLOR_RUN and len(runs) > 1:
            neighbor = flags[start - 1] if start > 0 else flags[end]
            flags[start:end] = [neighbor] * (end - start)
    return flags


def run_bounds(flags: list[bool]) -> list[tuple[int, int]]:
    starts = [0, *[index for index in range(1, len(flags)) if flags[index] != flags[index - 1]]]
    return list(zip(starts, [*starts[1:], len(flags)]))


def darkness_pieces(path: list[Pixel], sampler: ColorSampler) -> list[list[Pixel]]:
    bounds = run_bounds(darkness_flags(path, sampler))
    pieces = [path[start:min(end + 1, len(path))] for start, end in bounds]
    return [piece for piece in pieces if len(piece) > 1] or [path]


@dataclass(frozen=True)
class GridTransform:
    center_x: float
    center_y: float
    scale: float

    def point(self, point: Point) -> Point:
        return (point[0] - self.center_x) * self.scale, (point[1] - self.center_y) * self.scale

    def stroke(self, colored: ColoredStroke) -> ColoredStroke:
        return colored[0], [self.point(point) for point in colored[1]]

    def fill(self, fill: Fill) -> Fill:
        return Fill(fill.color, self.point(fill.point), fill.area * self.scale ** 2)


def grid_transform(strokes: list[ColoredStroke]) -> GridTransform:
    points = [point for _, stroke in strokes for point in stroke]
    xs, ys = [x for x, _ in points], [y for _, y in points]
    extent = max(max(xs) - min(xs), max(ys) - min(ys), 1.0)
    return GridTransform((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, 2 * GRID_LIMIT / extent)


def region_fill(region_mask: np.ndarray, pixels: np.ndarray, min_depth: float) -> Fill | None:
    depth = distance_transform_edt(region_mask)
    if depth.max() < min_depth:
        return None
    row, column = np.unravel_index(depth.argmax(), depth.shape)
    inner = pixels[depth > FILL_COLOR_DEPTH]
    color = tuple(int(value) for value in np.median(inner, axis=0))
    return Fill(color, (float(column), float(row)), float(region_mask.sum()))


def dark_lines(pixels: np.ndarray) -> np.ndarray:
    return dilation(is_dark(pixels), disk(LINE_THICKENING + 1))


def colored_pieces(pixels: np.ndarray) -> np.ndarray:
    tinted = distance_from_white(pixels) > FILL_DISTANCE_FROM_WHITE
    walls = dark_lines(pixels) | dilation(color_edges(pixels), disk(1))
    return binary_opening(tinted & ~walls, structure=disk(FILL_PIECE_RADIUS))


def pieces_fills(pieces: np.ndarray, pixels: np.ndarray, min_pixels: int, min_depth: float) -> list[Fill]:
    labels = label(pieces, connectivity=1)
    fills = [region_fill(labels == region.label, pixels, min_depth) for region in regionprops(labels)
             if region.area >= min_pixels]
    return [fill for fill in fills if fill is not None]


def fill_regions(pixels: np.ndarray) -> list[Fill]:
    return (pieces_fills(colored_pieces(pixels), pixels, MIN_FILL_PIXELS, MIN_FILL_DEPTH)
            + pieces_fills(dark_blobs(pixels), pixels, MIN_DARK_BLOB_PIXELS, DARK_BLOB_RADIUS))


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


def image_to_drawing(image: Image.Image) -> Drawing:
    original = np.asarray(image.convert("RGB"))
    pixels = working_pixels(image)
    strokes = component_strokes(pixels, ColorSampler(original, pixels.shape[1]))
    if not strokes:
        return Drawing([], [])
    transform = grid_transform(strokes)
    return Drawing(order_colored_strokes([transform.stroke(stroke) for stroke in strokes]),
                   [transform.fill(fill) for fill in fill_regions(pixels)],
                   SourceImage(pixels, transform))


def image_to_colored_strokes(image: Image.Image) -> list[ColoredStroke]:
    return image_to_drawing(image).strokes


def image_to_strokes(image: Image.Image) -> list[Stroke]:
    return [stroke for _, stroke in image_to_colored_strokes(image)]
