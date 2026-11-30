import json
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
from PIL import Image
from skimage.color import rgb2lab
from skimage.measure import label, regionprops

PALETTE_FILE = Path.home() / ".config" / "joyride" / "palette.json"
COLOR_BUCKET = 12
MIN_PATCH_PIXELS = 30
MIN_FILL_RATIO = 0.8
MAX_ASPECT_RATIO = 3.0
WHITE_LIGHTNESS = 92.0
WHITE_CHROMA = 12.0
COLORFUL_CHROMA = 18.0
LIGHTNESS_WEIGHT = 0.5
HUE_LIGHTNESS_WEIGHT = 0.6
SAME_POSITION_POINTS = 3
CELL_SAMPLE_FRACTION = 0.2
UNIFORM_COLOR_SPREAD = 10.0

Color = tuple[int, int, int]


@dataclass(frozen=True)
class Patch:
    color: Color
    x: int
    y: int


def color_buckets(pixels: np.ndarray) -> np.ndarray:
    quantized = pixels.astype(np.int32) // COLOR_BUCKET
    return quantized[..., 0] * 10000 + quantized[..., 1] * 100 + quantized[..., 2]


def touches_edge(bbox: tuple[int, int, int, int], shape: tuple[int, int]) -> bool:
    top, left, bottom, right = bbox
    return top == 0 or left == 0 or bottom == shape[0] or right == shape[1]


def is_patch_shaped(region, shape: tuple[int, int]) -> bool:
    top, left, bottom, right = region.bbox
    height, width = bottom - top, right - left
    aspect = max(height, width) / min(height, width)
    return (region.area >= MIN_PATCH_PIXELS
            and region.area / (height * width) >= MIN_FILL_RATIO
            and aspect <= MAX_ASPECT_RATIO
            and not touches_edge(region.bbox, shape))


def distinct_positions(values: list[int]) -> list[int]:
    positions: list[int] = []
    for value in sorted(values):
        if not positions or value - positions[-1] > SAME_POSITION_POINTS:
            positions.append(value)
    return positions


def grid_step(positions: list[int]) -> float | None:
    if len(positions) < 2:
        return None
    return float(np.median(np.diff(positions)))


def grid_line(anchor: int, step: float, start: int, end: int) -> list[float]:
    first = anchor - step * int((anchor - start) / step)
    return [value for value in np.arange(first, end, step) if start < value < end]


def sample_cell(pixels: np.ndarray, center_x: float, center_y: float, radius: int) -> Color | None:
    row, column = int(center_y), int(center_x)
    window = pixels[max(0, row - radius):row + radius + 1, max(0, column - radius):column + radius + 1].reshape(-1, 3)
    if window.size == 0 or window.std(axis=0).max() > UNIFORM_COLOR_SPREAD:
        return None
    return tuple(int(round(value)) for value in window.mean(axis=0))


def complete_grid(found: list[Patch], pixels: np.ndarray, left: int, top: int, width: int, height: int) -> list[Patch]:
    columns = distinct_positions([patch.x for patch in found])
    rows = distinct_positions([patch.y for patch in found])
    step_x = grid_step(columns)
    if step_x is None:
        return found
    step_y = grid_step(rows) or step_x
    scale_x, scale_y = pixels.shape[1] / width, pixels.shape[0] / height
    radius = max(1, int(min(step_x * scale_x, step_y * scale_y) * CELL_SAMPLE_FRACTION))
    patches = []
    for y in grid_line(rows[0], step_y, top, top + height):
        for x in grid_line(columns[0], step_x, left, left + width):
            color = sample_cell(pixels, (x - left) * scale_x, (y - top) * scale_y, radius)
            if color is not None:
                patches.append(Patch(color, round(x), round(y)))
    return patches


def detect_patches(image: Image.Image, left: int, top: int, width: int, height: int) -> list[Patch]:
    pixels = np.asarray(image.convert("RGB"))
    return complete_grid(box_patches(pixels, left, top, width, height), pixels, left, top, width, height)


def box_patches(pixels: np.ndarray, left: int, top: int, width: int, height: int) -> list[Patch]:
    regions = label(color_buckets(pixels), background=-1, connectivity=1)
    scale_x, scale_y = width / pixels.shape[1], height / pixels.shape[0]
    patches = []
    for region in regionprops(regions):
        if not is_patch_shaped(region, pixels.shape[:2]):
            continue
        rows, columns = region.coords[:, 0], region.coords[:, 1]
        color = tuple(int(round(value)) for value in pixels[rows, columns].mean(axis=0))
        center_row, center_column = region.centroid
        patches.append(Patch(color, round(left + (center_column + 0.5) * scale_x), round(top + (center_row + 0.5) * scale_y)))
    return patches


def lab(color: Color) -> np.ndarray:
    return rgb2lab(np.array([[color]], dtype=np.float64) / 255)[0, 0]


def lightness(color: Color) -> float:
    return float(lab(color)[0])


def chroma(lab_color: np.ndarray) -> float:
    return float(np.hypot(lab_color[1], lab_color[2]))


def is_white(lab_color: np.ndarray) -> bool:
    return lab_color[0] > WHITE_LIGHTNESS and chroma(lab_color) < WHITE_CHROMA


def is_colorful(lab_color: np.ndarray) -> bool:
    return chroma(lab_color) >= COLORFUL_CHROMA


def color_distance(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.hypot(LIGHTNESS_WEIGHT * (a[0] - b[0]), np.hypot(a[1] - b[1], a[2] - b[2])))


def hue_degrees(lab_color: np.ndarray) -> float:
    return float(np.degrees(np.arctan2(lab_color[2], lab_color[1])))


def hue_distance(a: np.ndarray, b: np.ndarray) -> float:
    difference = abs(hue_degrees(a) - hue_degrees(b)) % 360
    return min(difference, 360 - difference) + HUE_LIGHTNESS_WEIGHT * abs(a[0] - b[0])


def nearest_patch(color: Color, patches: list[Patch]) -> Patch | None:
    candidates = [(patch, lab(patch.color)) for patch in patches]
    candidates = [(patch, value) for patch, value in candidates if not is_white(value)]
    target = lab(color)
    colorful = [(patch, value) for patch, value in candidates if is_colorful(value)]
    if is_colorful(target) and colorful:
        return min(colorful, key=lambda candidate: hue_distance(candidate[1], target))[0]
    if not candidates:
        return None
    return min(candidates, key=lambda candidate: color_distance(candidate[1], target))[0]


def save_palette(patches: list[Patch], path: Path = PALETTE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(patch) for patch in patches]))


def load_palette(path: Path = PALETTE_FILE) -> list[Patch]:
    if not path.exists():
        return []
    return [Patch(tuple(entry["color"]), entry["x"], entry["y"]) for entry in json.loads(path.read_text())]
