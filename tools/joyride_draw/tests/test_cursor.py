import pytest

from tools.joyride_draw.cursor import CursorError, ScreenPosition, parse_cursor_reply


def test_flips_y_to_top_left_origin():
    assert parse_cursor_reply("1613.4,394.6,3440,1440") == ScreenPosition(x=1613, y=1045, width=3440, height=1440)


def test_rejects_cursor_on_other_display():
    with pytest.raises(CursorError):
        parse_cursor_reply("4000,300,3440,1440")


def test_rejects_cursor_above_main_display():
    with pytest.raises(CursorError):
        parse_cursor_reply("100,1500,3440,1440")


def test_rejects_garbage():
    with pytest.raises(CursorError):
        parse_cursor_reply("execution error")
