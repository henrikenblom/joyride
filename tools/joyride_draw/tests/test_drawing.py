from tools.joyride_draw.cursor import ScreenPosition
from tools.joyride_draw.drawing import (
    begin_command,
    parse_stroke_line,
    stroke_commands,
    strokes_from_chunks,
)


def test_parse_stroke_line():
    assert parse_stroke_line("-50,0 50,10 0,-20") == [(-50, 0), (50, 10), (0, -20)]


def test_parse_stroke_line_tolerates_spacing_and_decimals():
    assert parse_stroke_line("  1.5, 2   3,4 \r") == [(1.5, 2), (3, 4)]


def test_parse_stroke_line_clamps_to_grid():
    assert parse_stroke_line("150,-300 0,0") == [(100, -100), (0, 0)]


def test_parse_stroke_line_ignores_non_stroke_lines():
    for line in ["", "```", "Here is a balloon:", "1,2 x,3", "1,2,3"]:
        assert parse_stroke_line(line) is None


def test_strokes_from_chunks_splits_lines_across_chunks():
    chunks = ["```\n-10,0 1", "0,0\n5,5", "\n0,0 0,10", " 10,10"]
    assert list(strokes_from_chunks(chunks)) == [
        [(-10, 0), (10, 0)],
        [(5, 5)],
        [(0, 0), (0, 10), (10, 10)],
    ]


def test_strokes_from_chunks_is_lazy():
    def chunks():
        yield "1,1 2,2\n"
        raise AssertionError("read too far")

    assert next(iter(strokes_from_chunks(chunks()))) == [(1, 1), (2, 2)]


def test_stroke_commands_scale_grid_to_shorter_side():
    assert stroke_commands([(-100, 0), (100, 50)], 400, 200) == ["PU", "GO -100 0", "PD", "GO 100 50", "PU"]


def test_single_point_stroke_is_a_dot():
    assert stroke_commands([(10, -20)], 200, 200) == ["DOT 10 -20"]


def test_stroke_commands_round_to_int():
    assert stroke_commands([(0.4, -0.6), (10.6, 2.4)], 200, 200)[1:4] == ["GO 0 -1", "PD", "GO 11 2"]


def test_begin_command():
    assert begin_command(ScreenPosition(x=1720, y=720, width=3440, height=1440)) == "BEGIN 1720 720 3440 1440"
