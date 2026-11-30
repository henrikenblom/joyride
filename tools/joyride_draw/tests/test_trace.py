import math

import pytest

from PIL import Image, ImageDraw

from tools.joyride_draw.trace import image_to_colored_strokes, image_to_strokes, order_strokes, simplify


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


def test_very_thick_line_is_drawn_as_its_outline():
    image = blank()
    ImageDraw.Draw(image).line([(200, 50), (200, 350)], fill="black", width=30)
    segments = [(a, b) for stroke in image_to_strokes(image) for a, b in zip(stroke, stroke[1:])]
    long_sides = [(a, b) for a, b in segments if abs(b[1] - a[1]) > 100]
    assert len(long_sides) == 2
    assert all(abs(a[0]) > 5 and abs(b[0]) > 5 for a, b in long_sides)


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


def color_close(actual, expected, tolerance=40):
    return all(abs(a - e) <= tolerance for a, e in zip(actual, expected))


def test_colored_lines_keep_their_colors():
    from tools.joyride_draw.trace import image_to_colored_strokes
    image = blank()
    draw = ImageDraw.Draw(image)
    draw.line([(50, 60), (350, 60)], fill=(220, 20, 20), width=8)
    draw.ellipse([120, 140, 280, 300], outline=(20, 40, 220), width=8)
    colored = image_to_colored_strokes(image)
    assert len(colored) == 2
    colors = [color for color, _ in colored]
    assert any(color_close(color, (220, 20, 20)) for color in colors)
    assert any(color_close(color, (20, 40, 220)) for color in colors)


def test_light_colored_lines_are_traced():
    from tools.joyride_draw.trace import image_to_colored_strokes
    image = blank()
    ImageDraw.Draw(image).line([(50, 200), (350, 200)], fill=(250, 220, 40), width=8)
    colored = image_to_colored_strokes(image)
    assert len(colored) == 1
    assert color_close(colored[0][0], (250, 220, 40))


def test_black_drawing_traces_the_same_strokes_in_both_modes():
    from tools.joyride_draw.trace import image_to_colored_strokes
    image = blank()
    draw = ImageDraw.Draw(image)
    draw.line([(50, 200), (350, 200)], fill="black", width=6)
    draw.ellipse([100, 50, 300, 150], outline="black", width=6)
    assert [stroke for _, stroke in image_to_colored_strokes(image)] == image_to_strokes(image)


@pytest.mark.parametrize("width", [1, 2, 3])
def test_thin_lines_keep_their_full_color(width):
    from tools.joyride_draw.trace import image_to_colored_strokes
    image = Image.new("RGB", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.line([(100, 300), (900, 300)], fill=(0, 0, 0), width=width)
    draw.line([(100, 700), (900, 700)], fill=(210, 20, 20), width=width)
    colors = sorted(color for color, _ in image_to_colored_strokes(image))
    assert color_close(colors[0], (0, 0, 0), tolerance=30)
    assert color_close(colors[1], (210, 20, 20), tolerance=30)


@pytest.mark.parametrize("color", [(225, 195, 185), (240, 170, 200), (180, 180, 180)])
def test_pale_lines_are_traced(color):
    from tools.joyride_draw.trace import image_to_colored_strokes
    image = blank()
    ImageDraw.Draw(image).line([(50, 200), (350, 200)], fill=color, width=6)
    colored = image_to_colored_strokes(image)
    assert len(colored) == 1
    assert color_close(colored[0][0], color, tolerance=30)


def test_faint_noise_is_not_ink():
    image = Image.new("RGB", (400, 400), (245, 245, 242))
    assert image_to_strokes(image) == []


def test_close_parallel_lines_stay_separate():
    image = Image.new("RGB", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.line([(100, 500), (900, 500)], fill="black", width=4)
    draw.line([(100, 514), (900, 514)], fill="black", width=4)
    assert len(image_to_strokes(image)) == 2


def test_small_details_inside_a_shape_survive():
    image = Image.new("RGB", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse([200, 200, 800, 800], outline="black", width=5)
    draw.ellipse([400, 420, 416, 436], fill="black")
    draw.ellipse([600, 420, 616, 436], fill="black")
    draw.arc([420, 520, 600, 640], start=20, end=160, fill="black", width=4)
    strokes = image_to_strokes(image)
    assert sum(1 for stroke in strokes if len(stroke) == 1) == 2
    assert len(strokes) == 4


def test_short_pieces_between_junctions_are_kept():
    image = Image.new("RGB", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.line([(100, 600), (900, 600)], fill="black", width=4)
    for offset in range(0, 41, 10):
        draw.line([(500 + offset, 560), (500 + offset, 600)], fill="black", width=3)
        draw.line([(500, 560 + offset), (540, 560 + offset)], fill="black", width=3)
    strokes = image_to_strokes(image)
    lattice_points = [point for stroke in strokes for point in stroke if 0 <= point[0] <= 10 and point[1] < 5]
    assert len(lattice_points) >= 20
    assert len(strokes) <= 10


def test_filled_shape_is_drawn_as_its_outline():
    from PIL import ImageDraw
    image = Image.new("RGB", (1024, 1024), "white")
    ImageDraw.Draw(image).rectangle([312, 312, 712, 712], fill=(130, 130, 130), outline=(0, 0, 0), width=5)
    points = [point for _, stroke in image_to_colored_strokes(image) for point in stroke]
    assert points
    near_edge = [point for point in points if max(abs(point[0]), abs(point[1])) > 30]
    assert len(near_edge) == len(points)


def filled_square_image():
    image = Image.new("RGB", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([212, 212, 612, 612], fill=(230, 60, 40), outline=(0, 0, 0), width=6)
    draw.line([(700, 200), (900, 800)], fill=(0, 0, 0), width=6)
    return image


def test_filled_area_becomes_a_fill_with_its_color_and_an_inside_point():
    from tools.joyride_draw.trace import image_to_drawing
    drawing = image_to_drawing(filled_square_image())
    assert len(drawing.fills) == 1
    fill = drawing.fills[0]
    assert all(abs(channel - expected) < 25 for channel, expected in zip(fill.color, (230, 60, 40)))
    points = [point for _, stroke in drawing.strokes for point in stroke]
    left, right = min(x for x, _ in points), max(x for x, _ in points)
    top = min(y for _, y in points)
    pixels_per_grid = (900 - 209) / (right - left)
    square_center = (left + (412 - 209) / pixels_per_grid, top + (412 - 197) / pixels_per_grid)
    assert math.dist(fill.point, square_center) < 15
    square_area = (400 / pixels_per_grid) ** 2
    assert 0.7 < fill.area / square_area < 1.1


def test_line_art_has_no_fills():
    from tools.joyride_draw.trace import image_to_drawing
    image = blank(1024)
    ImageDraw.Draw(image).ellipse([128, 128, 896, 896], outline="black", width=8)
    assert image_to_drawing(image).fills == []


def test_source_colors_are_looked_up_at_grid_points():
    import numpy as np
    from tools.joyride_draw.trace import image_to_drawing
    drawing = image_to_drawing(filled_square_image())
    fill = drawing.fills[0]
    colors = drawing.source.colors_at(np.array([fill.point, (500.0, 500.0)]))
    assert all(abs(int(channel) - expected) < 25 for channel, expected in zip(colors[0], (230, 60, 40)))
    assert tuple(colors[1]) == (255, 255, 255)


def test_saturated_red_area_is_a_fill_not_a_dark_line():
    from tools.joyride_draw.trace import image_to_drawing
    image = Image.new("RGB", (1024, 1024), "white")
    ImageDraw.Draw(image).rectangle([312, 312, 712, 712], fill=(220, 40, 30), outline=(0, 0, 0), width=6)
    fills = image_to_drawing(image).fills
    assert len(fills) == 1
    assert fills[0].color[0] > 180


def test_dark_brown_area_is_a_fill_not_a_dark_line():
    from tools.joyride_draw.trace import image_to_drawing
    image = Image.new("RGB", (1024, 1024), "white")
    ImageDraw.Draw(image).rectangle([312, 312, 712, 712], fill=(96, 40, 13), outline=(20, 15, 10), width=6)
    assert len(image_to_drawing(image).fills) == 1


def test_edge_without_dark_outline_is_drawn_in_the_fill_color():
    from tools.joyride_draw.trace import image_to_drawing
    image = Image.new("RGB", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle([312, 312, 712, 712], fill=(160, 80, 50))
    draw.line([(312, 712), (712, 712)], fill=(0, 0, 0), width=8)
    draw.line([(312, 312), (312, 712)], fill=(0, 0, 0), width=8)
    draw.line([(712, 312), (712, 712)], fill=(0, 0, 0), width=8)
    strokes = image_to_drawing(image).strokes
    top = [(color, stroke) for color, stroke in strokes if all(y < -90 for _, y in stroke)]
    assert len(top) == 1
    color, stroke = top[0]
    assert color[0] > 100
    assert max(x for x, _ in stroke) - min(x for x, _ in stroke) > 150


def test_navy_outline_is_a_dark_line():
    from tools.joyride_draw.trace import image_to_drawing
    image = Image.new("RGB", (1024, 1024), "white")
    ImageDraw.Draw(image).rectangle([312, 312, 712, 712], fill=(0, 200, 250), outline=(10, 25, 80), width=8)
    drawing = image_to_drawing(image)
    assert len(drawing.fills) == 1
    assert len(drawing.strokes) == 1


def test_solid_dark_dot_is_outlined_and_filled_dark():
    from tools.joyride_draw.trace import image_to_drawing
    image = Image.new("RGB", (1024, 1024), "white")
    draw = ImageDraw.Draw(image)
    draw.ellipse([300, 300, 700, 700], fill="white", outline=(10, 10, 10), width=8)
    draw.ellipse([470, 470, 530, 530], fill=(10, 10, 10))
    drawing = image_to_drawing(image)
    assert any(stroke for _, stroke in drawing.strokes if all(math.hypot(x, y) < 20 for x, y in stroke))
    assert any(max(fill.color) < 60 for fill in drawing.fills)
