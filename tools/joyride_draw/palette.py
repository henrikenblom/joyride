import json
from dataclasses import asdict, dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image
from skimage.color import rgb2lab

PALETTE_FILE = Path.home() / ".config" / "joyride" / "palette.json"
MIN_PATCH_POINTS = 6
MAX_RUN_FRACTION = 0.34
RUN_COLOR_STEP = 12
MIN_WIDTH_OF_MEDIAN = 0.5
WHITE_LIGHTNESS = 92.0
WHITE_CHROMA = 12.0
COLORFUL_CHROMA = 18.0
LIGHTNESS_WEIGHT = 0.5
HUE_LIGHTNESS_WEIGHT = 0.6
SEARCH_MARGIN_POINTS = 100
SAME_COLOR_DISTANCE = 20.0

Color = tuple[int, int, int]


@dataclass(frozen=True)
class Patch:
    color: Color
    x: int
    y: int


@dataclass
class ScannedPatch:
    color: Color
    left: int
    right: int
    last_row: int
    center_xs: list[float] = field(default_factory=list)
    rows: list[int] = field(default_factory=list)
    widths: list[int] = field(default_factory=list)

    def overlaps(self, start: int, end: int) -> bool:
        return start < self.right and self.left < end

    def add_run(self, row: int, start: int, end: int) -> None:
        self.left, self.right, self.last_row = start, end, row
        self.center_xs.append((start + end) / 2)
        self.rows.append(row)
        self.widths.append(end - start)


def run_boundaries(row_pixels: np.ndarray) -> list[int]:
    steps = np.abs(np.diff(row_pixels.astype(np.int32), axis=0)).max(axis=1)
    return [0, *(np.nonzero(steps > RUN_COLOR_STEP)[0] + 1).tolist(), len(row_pixels)]


def color_runs(row_pixels: np.ndarray, min_length: int, max_length: int) -> list[tuple[int, int]]:
    boundaries = run_boundaries(row_pixels)
    return [(start, end) for start, end in zip(boundaries, boundaries[1:]) if min_length <= end - start <= max_length]


def run_color(row_pixels: np.ndarray, start: int, end: int) -> Color:
    return tuple(int(round(value)) for value in row_pixels[start:end].mean(axis=0))


def continued_patch(open_patches: list[ScannedPatch], color: Color, start: int, end: int) -> ScannedPatch | None:
    return next((patch for patch in open_patches if patch.overlaps(start, end) and same_color(patch.color, color)), None)


def scan_patches(pixels: np.ndarray, min_length: int) -> list[ScannedPatch]:
    max_length = int(pixels.shape[1] * MAX_RUN_FRACTION)
    patches: list[ScannedPatch] = []
    for row, row_pixels in enumerate(pixels):
        open_patches = [patch for patch in patches if patch.last_row == row - 1]
        for start, end in color_runs(row_pixels, min_length, max_length):
            color = run_color(row_pixels, start, end)
            patch = continued_patch(open_patches, color, start, end)
            if patch is None:
                patch = ScannedPatch(color, start, end, row)
                patches.append(patch)
            patch.add_run(row, start, end)
    tall_enough = [patch for patch in patches if len(patch.rows) >= min_length]
    return wide_enough(tall_enough)


def patch_width(patch: ScannedPatch) -> float:
    return float(np.median(patch.widths))


def wide_enough(patches: list[ScannedPatch]) -> list[ScannedPatch]:
    if not patches:
        return patches
    minimum = MIN_WIDTH_OF_MEDIAN * float(np.median([patch_width(patch) for patch in patches]))
    return [patch for patch in patches if patch_width(patch) >= minimum]


def detect_patches(image: Image.Image, left: int, top: int, width: int, height: int) -> list[Patch]:
    pixels = np.asarray(image.convert("RGB"))
    scale_x, scale_y = width / pixels.shape[1], height / pixels.shape[0]
    min_length = max(2, round(MIN_PATCH_POINTS / scale_x))
    return [Patch(patch.color,
                  round(left + (np.mean(patch.center_xs) + 0.5) * scale_x),
                  round(top + (np.mean(patch.rows) + 0.5) * scale_y))
            for patch in scan_patches(pixels, min_length)]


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


def search_region(patches: list[Patch]) -> tuple[int, int, int, int]:
    left = max(0, min(patch.x for patch in patches) - SEARCH_MARGIN_POINTS)
    top = max(0, min(patch.y for patch in patches) - SEARCH_MARGIN_POINTS)
    right = max(patch.x for patch in patches) + SEARCH_MARGIN_POINTS
    bottom = max(patch.y for patch in patches) + SEARCH_MARGIN_POINTS
    return left, top, right - left, bottom - top


def same_color(a: Color, b: Color) -> bool:
    return float(np.linalg.norm(np.subtract(a, b))) <= SAME_COLOR_DISTANCE


def screen_distance(a: Patch, b: Patch) -> float:
    return float(np.hypot(a.x - b.x, a.y - b.y))


def relocated(patch: Patch, found: list[Patch]) -> Patch | None:
    matches = [candidate for candidate in found if same_color(candidate.color, patch.color)]
    if not matches:
        return None
    nearest = min(matches, key=lambda candidate: screen_distance(candidate, patch))
    return Patch(patch.color, nearest.x, nearest.y)


def relocate_palette(saved: list[Patch], found: list[Patch]) -> list[Patch] | None:
    moved = [relocated(patch, found) for patch in saved]
    if any(patch is None for patch in moved):
        return None
    return moved


def save_palette(patches: list[Patch], path: Path = PALETTE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(patch) for patch in patches]))


def load_palette(path: Path = PALETTE_FILE) -> list[Patch]:
    if not path.exists():
        return []
    return [Patch(tuple(entry["color"]), entry["x"], entry["y"]) for entry in json.loads(path.read_text())]
