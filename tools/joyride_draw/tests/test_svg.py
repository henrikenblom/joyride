import pytest

from tools.joyride_draw.svg import strokes_from_svg_chunks, strokes_from_svg_line


def rounded(strokes):
    return [[(round(x, 1), round(y, 1)) for x, y in stroke] for stroke in strokes]


def test_path_with_lines_and_close():
    assert rounded(strokes_from_svg_line('<path d="M0 0 L10 0 L10 10 Z"/>')) == [[(0, 0), (10, 0), (10, 10), (0, 0)]]


def test_path_relative_and_horizontal_vertical():
    assert rounded(strokes_from_svg_line('<path d="m5,5 h10 v10 l-10,0"/>')) == [[(5, 5), (15, 5), (15, 15), (5, 15)]]


def test_path_implicit_lineto_after_moveto():
    assert rounded(strokes_from_svg_line('<path d="M0 0 10 0 10 10"/>')) == [[(0, 0), (10, 0), (10, 10)]]


def test_path_compact_numbers():
    assert rounded(strokes_from_svg_line('<path d="M1-2L3.5.5"/>')) == [[(1, -2), (3.5, 0.5)]]


def test_path_subpaths_become_separate_strokes():
    strokes = strokes_from_svg_line('<path d="M0 0 L10 0 M20 20 L30 20"/>')
    assert rounded(strokes) == [[(0, 0), (10, 0)], [(20, 20), (30, 20)]]


def test_cubic_curve_is_flattened_and_ends_on_target():
    stroke = strokes_from_svg_line('<path d="M0 0 C0 50 100 50 100 0"/>')[0]
    assert len(stroke) > 4
    assert stroke[0] == (0, 0)
    assert stroke[-1] == pytest.approx((100, 0))
    assert max(y for _, y in stroke) == pytest.approx(37.5, abs=1)


def test_quadratic_and_smooth_curves():
    stroke = strokes_from_svg_line('<path d="M-100 0 Q-50 50 0 0 T100 0"/>')[0]
    assert stroke[-1] == pytest.approx((100, 0))
    assert min(y for _, y in stroke) == pytest.approx(-25, abs=1)


def test_smooth_cubic_reflects_control_point():
    stroke = strokes_from_svg_line('<path d="M0 0 C0 40 40 40 40 0 S80 -40 80 0"/>')[0]
    assert stroke[-1] == pytest.approx((80, 0))
    assert min(y for _, y in stroke) == pytest.approx(-30, abs=1)


def test_arc_command_is_flattened():
    stroke = strokes_from_svg_line('<path d="M-50 0 A50 50 0 0 1 50 0"/>')[0]
    assert stroke[-1] == pytest.approx((50, 0))
    assert min(y for _, y in stroke) == pytest.approx(-50, abs=1)


def test_circle_is_closed_loop():
    stroke = strokes_from_svg_line('<circle cx="10" cy="20" r="30"/>')[0]
    assert stroke[0] == pytest.approx(stroke[-1])
    assert max(x for x, _ in stroke) == pytest.approx(40, abs=0.5)
    assert len(stroke) >= 16


def test_ellipse_uses_both_radii():
    stroke = strokes_from_svg_line('<ellipse cx="0" cy="0" rx="40" ry="10"/>')[0]
    assert max(x for x, _ in stroke) == pytest.approx(40, abs=0.5)
    assert max(y for _, y in stroke) == pytest.approx(10, abs=0.5)


def test_small_circle_becomes_dot():
    assert strokes_from_svg_line('<circle cx="5" cy="6" r="1"/>') == [[(5, 6)]]


def test_line_rect_polyline_polygon():
    assert strokes_from_svg_line('<line x1="0" y1="0" x2="10" y2="5"/>') == [[(0, 0), (10, 5)]]
    assert strokes_from_svg_line('<rect x="0" y="0" width="10" height="5"/>') == [[(0, 0), (10, 0), (10, 5), (0, 5), (0, 0)]]
    assert strokes_from_svg_line('<polyline points="0,0 5,5 10,0"/>') == [[(0, 0), (5, 5), (10, 0)]]
    assert strokes_from_svg_line('<polygon points="0,0 5,5 10,0"/>') == [[(0, 0), (5, 5), (10, 0), (0, 0)]]


def test_coordinates_clamp_to_grid():
    assert strokes_from_svg_line('<line x1="-300" y1="0" x2="10" y2="150"/>') == [[(-100, 0), (10, 100)]]


def test_non_shape_lines_are_ignored():
    for line in ["<svg viewBox='-100 -100 200 200'>", "</svg>", "```", "Here is a balloon", '<path d="garbage"/>', ""]:
        assert strokes_from_svg_line(line) == []


def test_chunks_split_across_elements():
    chunks = ['<line x1="0" y1="0" x2', '="1" y2="1"/>\n<line x1="2"', ' y1="2" x2="3" y2="3"/>']
    assert list(strokes_from_svg_chunks(chunks)) == [[(0, 0), (1, 1)], [(2, 2), (3, 3)]]


def test_several_elements_on_one_line():
    line = '<line x1="0" y1="0" x2="1" y2="1"/><line x1="2" y1="2" x2="3" y2="3"/>'
    assert list(strokes_from_svg_chunks([line])) == [[(0, 0), (1, 1)], [(2, 2), (3, 3)]]
