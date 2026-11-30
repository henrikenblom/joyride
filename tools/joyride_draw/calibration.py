from dataclasses import dataclass

from .cursor import ScreenPosition

MARGIN_FRACTION = 0.05


@dataclass(frozen=True)
class DrawingArea:
    left: int
    top: int
    right: int
    bottom: int
    screen_width: int
    screen_height: int

    @property
    def width(self) -> int:
        return self.right - self.left

    @property
    def height(self) -> int:
        return self.bottom - self.top


class CalibrationError(ValueError):
    pass


def area_from_corners(first: ScreenPosition, second: ScreenPosition) -> DrawingArea:
    area = DrawingArea(
        left=min(first.x, second.x),
        top=min(first.y, second.y),
        right=max(first.x, second.x),
        bottom=max(first.y, second.y),
        screen_width=first.width,
        screen_height=first.height,
    )
    if area.width == 0 or area.height == 0:
        raise CalibrationError("The two corners must span an area. Click the top-left and then the bottom-right corner.")
    return area


def shrink_by_margin(extent: int) -> int:
    return round(extent * (1 - 2 * MARGIN_FRACTION))


def place_in_area(area: DrawingArea, size_limit: tuple[int, int] | None) -> tuple[ScreenPosition, int, int]:
    width = shrink_by_margin(area.width)
    height = shrink_by_margin(area.height)
    if size_limit is not None:
        width = min(width, size_limit[0])
        height = min(height, size_limit[1])
    center = ScreenPosition(
        x=(area.left + area.right) // 2,
        y=(area.top + area.bottom) // 2,
        width=area.screen_width,
        height=area.screen_height,
    )
    return center, width, height
