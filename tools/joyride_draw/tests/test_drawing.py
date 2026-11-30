import json

import pytest

from tools.joyride_draw.cursor import ScreenPosition
from tools.joyride_draw.drawing import (
    Drawing,
    DrawingFormatError,
    parse_drawing,
    scale_drawing,
    to_commands,
)


ORIGIN = ScreenPosition(x=1720, y=720, width=3440, height=1440)


def xs(drawing):
    return [x for stroke in drawing.strokes for x, _ in stroke] + [x for x, _ in drawing.dots]


def ys(drawing):
    return [y for stroke in drawing.strokes for _, y in stroke] + [y for _, y in drawing.dots]


def test_parse_plain_json():
    drawing = parse_drawing('{"strokes": [[[0, 0], [10, 5]]], "dots": [[1, 2]]}')
    assert drawing == Drawing(strokes=[[(0, 0), (10, 5)]], dots=[(1, 2)])


def test_parse_json_inside_code_fence_and_prose():
    text = 'Here you go:\n```json\n{"strokes": [[[0, 0], [1, 1]]]}\n```\nEnjoy!'
    assert parse_drawing(text).strokes == [[(0, 0), (1, 1)]]


def test_parse_clamps_points_to_grid():
    drawing = parse_drawing('{"strokes": [[[150, -300], [0, 0]]]}')
    assert drawing.strokes[0][0] == (100, -100)


def test_parse_rejects_too_many_points():
    stroke = [[i % 100, 0] for i in range(401)]
    with pytest.raises(DrawingFormatError):
        parse_drawing(json.dumps({"strokes": [stroke]}))


@pytest.mark.parametrize("text", ["nope", '{"strokes": "x"}', '{"strokes": [[[1]]]}', '{"strokes": []}'])
def test_parse_rejects_invalid(text):
    with pytest.raises(DrawingFormatError):
        parse_drawing(text)


def test_parse_drops_single_point_strokes_into_dots():
    drawing = parse_drawing('{"strokes": [[[5, 5]], [[0, 0], [1, 1]]]}')
    assert drawing.strokes == [[(0, 0), (1, 1)]]
    assert drawing.dots == [(5, 5)]


def test_scale_fits_box_preserving_aspect():
    drawing = Drawing(strokes=[[(-100, -50), (100, 50)]], dots=[])
    scaled = scale_drawing(drawing, 100, 200)
    assert min(xs(scaled)) == pytest.approx(-50)
    assert max(xs(scaled)) == pytest.approx(50)
    assert min(ys(scaled)) == pytest.approx(-25)
    assert max(ys(scaled)) == pytest.approx(25)


def test_scale_centers_on_origin():
    drawing = Drawing(strokes=[[(0, 0), (100, 0)]], dots=[(50, 20)])
    scaled = scale_drawing(drawing, 200, 200)
    assert min(xs(scaled)) == pytest.approx(-100)
    assert max(xs(scaled)) == pytest.approx(100)
    assert (min(ys(scaled)) + max(ys(scaled))) / 2 == pytest.approx(0)


def test_to_commands_sequence():
    drawing = Drawing(strokes=[[(0, 0), (10, 0), (10, 10)]], dots=[(5, 5)])
    assert to_commands(drawing, ORIGIN) == [
        "BEGIN 1720 720 3440 1440", "PU", "GO 0 0", "PD", "GO 10 0", "GO 10 10", "PU", "DOT 5 5", "END",
    ]


def test_to_commands_rounds_to_int():
    drawing = Drawing(strokes=[[(0.4, -0.6), (10.5, 2.49)]], dots=[])
    assert to_commands(drawing, ORIGIN)[2:5] == ["GO 0 -1", "PD", "GO 10 2"]
