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


def detect_patches(image: Image.Image, left: int, top: int, width: int, height: int) -> list[Patch]:
    pixels = np.asarray(image.convert("RGB"))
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


def nearest_patch(color: Color, patches: list[Patch]) -> Patch | None:
    candidates = [patch for patch in patches if lab(patch.color)[0] <= WHITE_LIGHTNESS]
    if not candidates:
        return None
    target = lab(color)
    return min(candidates, key=lambda patch: float(np.linalg.norm(lab(patch.color) - target)))


def save_palette(patches: list[Patch], path: Path = PALETTE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps([asdict(patch) for patch in patches]))


def load_palette(path: Path = PALETTE_FILE) -> list[Patch]:
    if not path.exists():
        return []
    return [Patch(tuple(entry["color"]), entry["x"], entry["y"]) for entry in json.loads(path.read_text())]
