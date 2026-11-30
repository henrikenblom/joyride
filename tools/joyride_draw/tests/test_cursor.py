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


def test_capture_region_turns_screencapture_failure_into_capture_error(monkeypatch):
    import subprocess
    import pytest
    from tools.joyride_draw import cursor

    def failing_run(*args, **kwargs):
        raise subprocess.CalledProcessError(1, "screencapture")

    monkeypatch.setattr(cursor.subprocess, "run", failing_run)
    with pytest.raises(cursor.CaptureError):
        cursor.capture_region(0, 0, 10, 10)


def test_capture_region_without_written_file_is_a_capture_error(monkeypatch):
    import pytest
    from tools.joyride_draw import cursor
    monkeypatch.setattr(cursor.subprocess, "run", lambda *args, **kwargs: None)
    with pytest.raises(cursor.CaptureError):
        cursor.capture_region(0, 0, 10, 10)
