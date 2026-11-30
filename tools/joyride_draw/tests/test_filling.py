import numpy as np
from PIL import Image, ImageDraw

from tools.joyride_draw.filling import flooded_region, is_fillable_seed, matches_source


def canvas_with_square():
    image = Image.new("RGB", (400, 400), "white")
    ImageDraw.Draw(image).rectangle([100, 100, 300, 300], outline="black", width=3)
    return np.asarray(image)


def test_flooded_region_stops_at_lines():
    region = flooded_region(canvas_with_square(), (200, 200))
    assert 190 * 190 < region.sum() < 200 * 200


def test_seed_must_be_blank_and_inside():
    canvas = canvas_with_square()
    assert is_fillable_seed(canvas, (200, 200))
    assert not is_fillable_seed(canvas, (100, 200))
    assert not is_fillable_seed(canvas, (500, 200))


RED = (220, 40, 30)


def test_region_of_one_color_in_the_source_matches():
    colors = np.array([RED] * 90 + [(0, 0, 0)] * 30 + [(215, 45, 35)] * 10)
    assert matches_source(colors, RED)


def test_region_spilling_into_white_does_not_match():
    colors = np.array([RED] * 50 + [(255, 255, 255)] * 50)
    assert not matches_source(colors, RED)


def test_region_of_another_color_does_not_match():
    assert not matches_source(np.array([(30, 60, 220)] * 100), RED)


def test_mode_round_trips_and_defaults_to_plain(tmp_path):
    from tools.joyride_draw.mode import load_mode, save_mode
    path = tmp_path / "mode"
    assert load_mode(path) == "plain"
    save_mode("skribblio", path)
    assert load_mode(path) == "skribblio"
    path.write_text("nonsense")
    assert load_mode(path) == "plain"


def test_dark_fill_matches_a_dark_source_region():
    assert matches_source(np.array([(10, 10, 20)] * 100), (12, 12, 12))
