import json

from tools.joyride_draw.__main__ import Session, handle_input
from tools.joyride_draw.cursor import CursorError, ScreenPosition
from tools.joyride_draw.tests.test_link import FakePort

VALID_DRAWING = ["-100,0 1", "00,0\n"]


def make_session(llm_answers, port=None):
    answers = list(llm_answers)
    prompts = []

    def fake_stream(prompt):
        prompts.append(prompt)
        return iter(answers.pop(0))

    session = Session(stream_llm=fake_stream, port=port or FakePort([b"ok\n"] * 20),
                      locate_cursor=lambda: ScreenPosition(x=100, y=200, width=3440, height=1440),
                      save_area=lambda area: None)
    return session, prompts


def test_size_command_updates_session():
    session, _ = make_session([])
    handle_input("size: 100 250", session)
    assert session.size == (100, 250)


def test_size_command_rejects_bad_input():
    session, _ = make_session([])
    message = handle_input("size: x", session)
    assert message
    assert session.size is None


def test_draw_streams_strokes_between_begin_and_end():
    session, _ = make_session([VALID_DRAWING])
    assert handle_input("draw: balloon", session) == "Done"
    assert session.port.written == [
        b"BEGIN 100 200 3440 1440\n", b"PU\n", b"GO -200 0\n", b"PD\n", b"GO 200 0\n", b"PU\n", b"END\n",
    ]


def test_draw_stops_at_point_limit():
    session, _ = make_session([["0,0 1,1\n"] * 300], port=FakePort([b"ok\n"] * 2000))
    handle_input("draw: balloon", session)
    gos = [line for line in session.port.written if line.startswith(b"GO")]
    assert len(gos) == 400


def test_draw_retries_once_without_strokes():
    session, prompts = make_session([["nope"], VALID_DRAWING])
    message = handle_input("draw: balloon", session)
    assert len(prompts) == 2
    assert message == "Done"
    assert session.port.written[0] == b"BEGIN 100 200 3440 1440\n"


def test_draw_gives_up_after_second_empty_answer():
    session, prompts = make_session([["nope"], ["still nope"]])
    message = handle_input("draw: balloon", session)
    assert len(prompts) == 2
    assert "drawing" in message.lower()
    assert session.port.written == []


def test_draw_reports_aborted():
    session, _ = make_session([VALID_DRAWING], port=FakePort([b"ok\n", b"aborted\n"]))
    assert handle_input("draw: balloon", session) == "Aborted"


def test_draw_refuses_when_cursor_is_off_the_main_display():
    session, _ = make_session([VALID_DRAWING])

    def off_screen():
        raise CursorError("Move the cursor to the main display")

    session.locate_cursor = off_screen
    assert "main display" in handle_input("draw: balloon", session)
    assert session.port.written == []


def make_clicks(*positions):
    remaining = list(positions)
    return lambda: remaining.pop(0)


def screen_point(x, y):
    return ScreenPosition(x=x, y=y, width=3440, height=1440)


def test_calibrate_records_area():
    session, _ = make_session([])
    session.wait_for_click = make_clicks(screen_point(100, 100), screen_point(1100, 600))
    message = handle_input("calibrate", session)
    assert (session.area.left, session.area.top, session.area.right, session.area.bottom) == (100, 100, 1100, 600)
    assert "1000 x 500" in message


def test_calibrate_saves_area():
    session, _ = make_session([])
    saved = []
    session.save_area = saved.append
    session.wait_for_click = make_clicks(screen_point(100, 100), screen_point(1100, 600))
    handle_input("calibrate", session)
    assert saved == [session.area]


def test_calibrate_rejects_empty_area():
    session, _ = make_session([])
    session.wait_for_click = make_clicks(screen_point(100, 100), screen_point(100, 100))
    message = handle_input("calibrate", session)
    assert session.area is None
    assert "corner" in message


def test_calibrate_rejects_click_off_the_main_display():
    session, _ = make_session([])

    def off_screen():
        raise CursorError("Move the cursor to the main display")

    session.wait_for_click = off_screen
    assert "main display" in handle_input("calibrate", session)
    assert session.area is None


def test_draw_uses_calibrated_area_instead_of_cursor():
    session, _ = make_session([VALID_DRAWING])
    session.wait_for_click = make_clicks(screen_point(100, 100), screen_point(1100, 600))
    handle_input("calibrate", session)

    def cursor_must_not_be_read():
        raise AssertionError("cursor read")

    session.locate_cursor = cursor_must_not_be_read
    assert handle_input("draw: balloon", session) == "Done"
    assert session.port.written[0] == b"BEGIN 600 350 3440 1440\n"
    assert b"GO -225 0\n" in session.port.written


def test_draw_reports_lost_connection_instead_of_crashing():
    import serial

    class DeadPort(FakePort):
        def write(self, data):
            raise serial.SerialException("write failed")

    session, _ = make_session([VALID_DRAWING], port=DeadPort([]))
    assert "connection" in handle_input("draw: balloon", session).lower()


def test_draw_works_without_colon():
    session, prompts = make_session([VALID_DRAWING])
    assert handle_input("draw winnie the pooh", session) == "Done"
    assert "winnie the pooh" in prompts[0]


def test_size_works_without_colon():
    session, _ = make_session([])
    handle_input("size 100 250", session)
    assert session.size == (100, 250)


def test_quit_returns_none():
    session, _ = make_session([])
    assert handle_input("quit", session) is None


def test_unknown_input_explains_usage():
    session, _ = make_session([])
    message = handle_input("hello", session)
    assert "draw <thing>" in message
    assert "calibrate" in message
