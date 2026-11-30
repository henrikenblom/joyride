import numpy as np
from scipy.ndimage import label

from .trace import is_dark

BLANK_DISTANCE = 40
SAME_REGION_DISTANCE = 40
SAME_COLOR_DISTANCE = 60
MIN_MATCHING_SHARE = 0.75
MIN_SAMPLES = 20

Pixel = tuple[int, int]
Color = tuple[int, int, int]


def color_distances(pixels: np.ndarray, color) -> np.ndarray:
    return np.sqrt(((pixels.astype(np.int32) - np.asarray(color, dtype=np.int32)) ** 2).sum(axis=-1))


def is_inside(pixels: np.ndarray, seed: Pixel) -> bool:
    x, y = seed
    return 0 <= y < pixels.shape[0] and 0 <= x < pixels.shape[1]


def is_fillable_seed(pixels: np.ndarray, seed: Pixel) -> bool:
    return is_inside(pixels, seed) and float(color_distances(pixels[seed[1], seed[0]], (255, 255, 255))) < BLANK_DISTANCE


def flooded_region(pixels: np.ndarray, seed: Pixel) -> np.ndarray:
    x, y = seed
    regions, _ = label(color_distances(pixels, pixels[y, x]) < SAME_REGION_DISTANCE)
    return regions == regions[y, x]


def matches_source(colors: np.ndarray, fill_color: Color) -> bool:
    dark_fill = bool(is_dark(np.asarray(fill_color)))
    colored = colors if dark_fill else colors[~is_dark(colors)]
    if len(colored) < MIN_SAMPLES:
        return False
    return float((color_distances(colored, fill_color) < SAME_COLOR_DISTANCE).mean()) >= MIN_MATCHING_SHARE


BUCKET_KEY = ord("f")
BRUSH_KEY = ord("b")


def key_command(key: int) -> str:
    return f"KEY {key}"


def click_commands(offset_x: int, offset_y: int) -> list[str]:
    return ["PU", f"GO {offset_x} {offset_y}", "PD", "PU"]


def drawing_region(center_x: int, center_y: int, half_size: float) -> tuple[int, int, int, int]:
    left = max(0, round(center_x - half_size))
    top = max(0, round(center_y - half_size))
    size = round(2 * half_size)
    return left, top, size, size
