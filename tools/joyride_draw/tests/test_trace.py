import math

from PIL import Image, ImageDraw

from tools.joyride_draw.trace import image_to_strokes, order_strokes, simplify


def blank(size=400):
    return Image.new("RGB", (size, size), "white")


def all_points(strokes):
    return [point for stroke in strokes for point in stroke]


def test_straight_line_becomes_one_short_stroke():
    image = blank()
    ImageDraw.Draw(image).line([(50, 200), (350, 200)], fill="black", width=8)
    strokes = image_to_strokes(image)
    assert len(strokes) == 1
    assert len(strokes[0]) <= 3
    xs = sorted(x for x, _ in strokes[0])
    assert xs[0] < -90 and xs[-1] > 90


def test_circle_becomes_closed_round_stroke():
    image = blank()
    ImageDraw.Draw(image).ellipse([50, 50, 350, 350], outline="black", width=8)
    strokes = image_to_strokes(image)
    assert len(strokes) == 1
    stroke = strokes[0]
    assert math.dist(stroke[0], stroke[-1]) < 10
    radii = [math.hypot(x, y) for x, y in stroke]
    assert min(radii) > 85 and max(radii) < 105
    assert len(stroke) >= 12


def test_thick_line_is_traced_once_along_its_center():
    image = blank()
    ImageDraw.Draw(image).line([(200, 50), (200, 350)], fill="black", width=30)
    strokes = image_to_strokes(image)
    assert len(strokes) == 1
    assert all(abs(x) < 10 for x, _ in strokes[0])


def test_drawing_keeps_aspect_ratio_and_is_centered():
    image = blank()
    ImageDraw.Draw(image).rectangle([100, 150, 300, 250], outline="black", width=6)
    points = all_points(image_to_strokes(image))
    xs, ys = [x for x, _ in points], [y for _, y in points]
    assert min(xs) < -95 and max(xs) > 95
    assert -55 < min(ys) < -45 and 45 < max(ys) < 55


def test_junction_splits_into_connected_strokes():
    image = blank()
    draw = ImageDraw.Draw(image)
    draw.line([(50, 200), (350, 200)], fill="black", width=6)
    draw.line([(200, 200), (200, 350)], fill="black", width=6)
    strokes = image_to_strokes(image)
    assert 2 <= len(strokes) <= 3
    assert all(abs(x) <= 101 and abs(y) <= 101 for x, y in all_points(strokes))


def test_specks_are_ignored():
    image = blank()
    draw = ImageDraw.Draw(image)
    draw.line([(50, 200), (350, 200)], fill="black", width=6)
    draw.point([(20, 20), (380, 380)], fill="black")
    assert len(image_to_strokes(image)) == 1


def test_small_blob_becomes_dot():
    image = blank()
    draw = ImageDraw.Draw(image)
    draw.line([(50, 300), (350, 300)], fill="black", width=6)
    draw.ellipse([195, 95, 207, 107], fill="black")
    strokes = image_to_strokes(image)
    assert any(len(stroke) == 1 for stroke in strokes)


def test_blank_image_gives_no_strokes():
    assert image_to_strokes(blank()) == []


def test_simplify_drops_collinear_points():
    assert simplify([(0, 0), (1, 0.01), (2, 0), (2, 5)], tolerance=0.5) == [(0, 0), (2, 0), (2, 5)]


def test_order_strokes_starts_each_stroke_near_the_last_end():
    strokes = [[(0, 0), (10, 0)], [(100, 0), (90, 0)], [(11, 0), (50, 0)]]
    assert order_strokes(strokes) == [[(0, 0), (10, 0)], [(11, 0), (50, 0)], [(90, 0), (100, 0)]]
