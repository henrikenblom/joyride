import pytest

from tools.joyride_draw.calibration import CalibrationError, DrawingArea, area_from_corners, place_in_area
from tools.joyride_draw.cursor import ScreenPosition


def corner(x, y):
    return ScreenPosition(x=x, y=y, width=3440, height=1440)


def test_area_from_corners():
    assert area_from_corners(corner(100, 100), corner(1100, 600)) == DrawingArea(
        left=100, top=100, right=1100, bottom=600, screen_width=3440, screen_height=1440)


def test_area_from_swapped_corners_is_normalized():
    area = area_from_corners(corner(1100, 600), corner(100, 100))
    assert (area.left, area.top, area.right, area.bottom) == (100, 100, 1100, 600)


@pytest.mark.parametrize("second", [corner(100, 100), corner(100, 600), corner(1100, 100)])
def test_area_rejects_empty(second):
    with pytest.raises(CalibrationError):
        area_from_corners(corner(100, 100), second)


def test_place_centers_and_applies_margin():
    area = area_from_corners(corner(100, 100), corner(1100, 600))
    origin, width, height = place_in_area(area, None)
    assert origin == ScreenPosition(x=600, y=350, width=3440, height=1440)
    assert (width, height) == (900, 450)


def test_place_respects_size_limit():
    area = area_from_corners(corner(100, 100), corner(1100, 600))
    _, width, height = place_in_area(area, (300, 1000))
    assert (width, height) == (300, 450)


from tools.joyride_draw.calibration import load_area, save_area

AREA = DrawingArea(left=100, top=100, right=1100, bottom=600, screen_width=3440, screen_height=1440)


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "nested" / "calibration.json"
    save_area(AREA, path)
    assert load_area(path) == AREA


def test_load_missing_file_returns_none(tmp_path):
    assert load_area(tmp_path / "missing.json") is None


@pytest.mark.parametrize("content", ["not json", "[]", '{"left": 1}', '{"left": "a", "top": 0, "right": 1, "bottom": 1, "screen_width": 1, "screen_height": 1}'])
def test_load_corrupt_file_returns_none(tmp_path, content):
    path = tmp_path / "calibration.json"
    path.write_text(content)
    assert load_area(path) is None
