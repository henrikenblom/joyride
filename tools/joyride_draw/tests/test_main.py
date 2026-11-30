from contextlib import nullcontext

from tools.joyride_draw.__main__ import Session, handle_input
from tools.joyride_draw.cursor import CursorError, ScreenPosition
from tools.joyride_draw.tests.test_link import FakePort

VALID_DRAWING = ["-100,0 1", "00,0\n"]
CONTROL_COMMANDS = (b"STATUS\n", b"ARM\n", b"DISARM\n")


class FakeBoard:
    def __init__(self, statuses=("draw started",), drawing_responses=None):
        self.statuses = list(statuses)
        self.drawing_responses = list(drawing_responses) if drawing_responses is not None else None
        self.written = []
        self.pending = []

    def write(self, data: bytes):
        self.written.append(data)
        self.pending.append(self.respond(data))

    def respond(self, data: bytes) -> bytes:
        if data == b"STATUS\n":
            status = self.statuses.pop(0) if len(self.statuses) > 1 else self.statuses[0]
            return status.encode() + b"\n"
        if data in CONTROL_COMMANDS or self.drawing_responses is None:
            return b"ok\n"
        return self.drawing_responses.pop(0) if self.drawing_responses else b""

    def readline(self) -> bytes:
        return self.pending.pop(0)

    def drawing_lines(self):
        return [line for line in self.written if line not in CONTROL_COMMANDS]


class FakeStream:
    def __init__(self, chunks, on_close):
        self.chunks = iter(chunks)
        self.on_close = on_close

    def __iter__(self):
        return self

    def __next__(self):
        return next(self.chunks)

    def close(self):
        self.on_close()


def make_session(llm_answers, port=None, escape_after=None):
    answers = list(llm_answers)
    prompts = []
    closed = []

    def fake_stream(prompt):
        prompts.append(prompt)
        return FakeStream(answers.pop(0), lambda: closed.append(prompt))

    escape_checks = []

    def escape_pressed():
        escape_checks.append(1)
        return escape_after is not None and len(escape_checks) > escape_after

    session = Session(stream_llm=fake_stream, port=port or FakeBoard(),
                      locate_cursor=lambda: ScreenPosition(x=100, y=200, width=3440, height=1440),
                      save_area=lambda area: None,
                      sleep=lambda seconds: None,
                      listen_for_escape=lambda: nullcontext(escape_pressed))
    session.closed_streams = closed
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
    assert session.port.drawing_lines() == [
        b"BEGIN 100 200 3440 1440\n", b"PU\n", b"GO -200 0\n", b"PD\n", b"GO 200 0\n", b"PU\n", b"END\n",
    ]


def test_draw_stops_at_point_limit():
    session, _ = make_session([["0,0 1,1\n"] * 300])
    handle_input("draw: balloon", session)
    gos = [line for line in session.port.written if line.startswith(b"GO")]
    assert len(gos) == 400


def test_draw_retries_once_without_strokes():
    session, prompts = make_session([["nope"], VALID_DRAWING])
    message = handle_input("draw: balloon", session)
    assert len(prompts) == 2
    assert message == "Done"
    assert session.port.drawing_lines()[0] == b"BEGIN 100 200 3440 1440\n"


def test_draw_gives_up_after_second_empty_answer():
    session, prompts = make_session([["nope"], ["still nope"]])
    message = handle_input("draw: balloon", session)
    assert len(prompts) == 2
    assert "drawing" in message.lower()
    assert session.port.drawing_lines() == []


def test_draw_reports_aborted():
    session, _ = make_session([VALID_DRAWING], port=FakeBoard(drawing_responses=[b"ok\n", b"aborted\n"]))
    assert handle_input("draw: balloon", session) == "Aborted"


def test_draw_refuses_when_cursor_is_off_the_main_display():
    session, _ = make_session([VALID_DRAWING])

    def off_screen():
        raise CursorError("Move the cursor to the main display")

    session.locate_cursor = off_screen
    assert "main display" in handle_input("draw: balloon", session)
    assert session.port.drawing_lines() == []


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
    assert session.port.drawing_lines()[0] == b"BEGIN 600 350 3440 1440\n"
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


def test_waits_for_draw_mode_then_for_play_button(capsys):
    board = FakeBoard(statuses=["keyboard idle", "keyboard idle", "draw idle", "draw ready", "draw started"])
    session, _ = make_session([VALID_DRAWING], port=board)
    assert handle_input("draw balloon", session) == "Done"
    output = capsys.readouterr().out
    assert output.count("Draw mode") == 1
    assert output.count("▶") == 1
    first_arm = board.written.index(b"ARM\n")
    assert board.written[:first_arm].count(b"STATUS\n") == 3
    assert board.drawing_lines()[0].startswith(b"BEGIN")


def test_llm_starts_before_waiting():
    board = FakeBoard()
    session, prompts = make_session([VALID_DRAWING], port=board)
    started_with = []
    original_stream = session.stream_llm

    def recording_stream(prompt):
        started_with.append(len(board.written))
        return original_stream(prompt)

    session.stream_llm = recording_stream
    handle_input("draw balloon", session)
    assert started_with == [0]


def test_escape_cancels_waiting_and_stops_llm():
    session, _ = make_session([VALID_DRAWING], port=FakeBoard(statuses=["keyboard idle"]), escape_after=2)
    assert handle_input("draw balloon", session) == "Cancelled"
    assert session.port.drawing_lines() == []
    assert session.closed_streams


def test_cancel_after_arming_disarms():
    session, _ = make_session([VALID_DRAWING], port=FakeBoard(statuses=["draw idle", "draw ready"]), escape_after=3)
    assert handle_input("draw balloon", session) == "Cancelled"
    assert session.port.written[-1] == b"DISARM\n"


def test_abort_while_waiting_for_play():
    session, _ = make_session([VALID_DRAWING], port=FakeBoard(statuses=["draw idle", "draw ready", "draw aborted"]))
    assert handle_input("draw balloon", session) == "Aborted"
    assert session.port.drawing_lines() == []


def test_rearms_after_leaving_and_reentering_draw_mode():
    board = FakeBoard(statuses=["draw idle", "keyboard idle", "draw idle", "draw ready", "draw started"])
    session, _ = make_session([VALID_DRAWING], port=board)
    assert handle_input("draw balloon", session) == "Done"
    assert board.written.count(b"ARM\n") == 2


def test_quit_returns_none():
    session, _ = make_session([])
    assert handle_input("quit", session) is None


def test_unknown_input_explains_usage():
    session, _ = make_session([])
    message = handle_input("hello", session)
    assert "draw <thing>" in message
    assert "calibrate" in message
