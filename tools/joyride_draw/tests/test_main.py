from contextlib import nullcontext

from tools.joyride_draw.__main__ import Session, handle_input
from tools.joyride_draw.cursor import CursorError, ScreenPosition
from tools.joyride_draw.palette import Patch
from tools.joyride_draw.tests.test_link import FakePort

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


BLACK = (0, 0, 0)
DRAWING = [(BLACK, [(-100, 0), (100, 0)])]


def no_screen_capture(*area):
    from tools.joyride_draw.cursor import CaptureError
    raise CaptureError("no screen in tests")


def make_session(drawings=(), port=None, escape_after=None):
    remaining = list(drawings)
    generated_colored = []
    subjects = []

    def fake_generate(subject, colored):
        subjects.append(subject)
        generated_colored.append(colored)
        drawing = remaining.pop(0)
        if isinstance(drawing, Exception):
            raise drawing
        return drawing

    escape_checks = []

    def escape_pressed():
        escape_checks.append(1)
        return escape_after is not None and len(escape_checks) > escape_after

    session = Session(generate_drawing=fake_generate, port=port or FakeBoard(),
                      locate_cursor=lambda: ScreenPosition(x=100, y=200, width=3440, height=1440),
                      save_area=lambda area: None,
                      sleep=lambda seconds: None,
                      capture_region=no_screen_capture,
                      listen_for_escape=lambda: nullcontext(escape_pressed))
    session.generated_colored = generated_colored
    return session, subjects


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
    session, _ = make_session([DRAWING])
    assert handle_input("draw: balloon", session) == "Done"
    assert session.port.drawing_lines() == [
        b"BEGIN 100 200 3440 1440\n", b"PU\n", b"GO -200 0\n", b"PD\n", b"GO 200 0\n", b"PU\n", b"END\n",
    ]


def test_draw_stops_at_point_limit():
    session, _ = make_session([[(BLACK, [(0, 0), (1, 1)])] * 1500])
    handle_input("draw: balloon", session)
    gos = [line for line in session.port.written if line.startswith(b"GO")]
    assert len(gos) == 2500


def test_draw_reports_aborted():
    session, _ = make_session([DRAWING], port=FakeBoard(drawing_responses=[b"ok\n", b"aborted\n"]))
    assert handle_input("draw: balloon", session) == "Aborted"


def test_draw_refuses_when_cursor_is_off_the_main_display():
    session, _ = make_session([DRAWING])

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
    session, _ = make_session([DRAWING])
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

    session, _ = make_session([DRAWING], port=DeadPort([]))
    assert "connection" in handle_input("draw: balloon", session).lower()


def test_draw_works_without_colon():
    session, subjects = make_session([DRAWING])
    assert handle_input("draw winnie the pooh", session) == "Done"
    assert subjects == ["winnie the pooh"]


def test_size_works_without_colon():
    session, _ = make_session([])
    handle_input("size 100 250", session)
    assert session.size == (100, 250)


def test_waits_for_draw_mode_then_for_play_button(capsys):
    board = FakeBoard(statuses=["keyboard idle", "keyboard idle", "draw idle", "draw ready", "draw started"])
    session, _ = make_session([DRAWING], port=board)
    assert handle_input("draw balloon", session) == "Done"
    output = capsys.readouterr().out
    assert output.count("Draw mode") == 1
    assert output.count("▶") == 1
    first_arm = board.written.index(b"ARM\n")
    assert board.written[:first_arm].count(b"STATUS\n") == 3
    assert board.drawing_lines()[0].startswith(b"BEGIN")


def test_escape_cancels_waiting_and_stops_llm():
    session, _ = make_session([DRAWING], port=FakeBoard(statuses=["keyboard idle"]), escape_after=2)
    assert handle_input("draw balloon", session) == "Cancelled"
    assert session.port.drawing_lines() == []


def test_cancel_after_arming_disarms():
    session, _ = make_session([DRAWING], port=FakeBoard(statuses=["draw idle", "draw ready"]), escape_after=3)
    assert handle_input("draw balloon", session) == "Cancelled"
    assert session.port.written[-1] == b"DISARM\n"


def test_abort_while_waiting_for_play():
    session, _ = make_session([DRAWING], port=FakeBoard(statuses=["draw idle", "draw ready", "draw aborted"]))
    assert handle_input("draw balloon", session) == "Aborted"
    assert session.port.drawing_lines() == []


def test_rearms_after_leaving_and_reentering_draw_mode():
    board = FakeBoard(statuses=["draw idle", "keyboard idle", "draw idle", "draw ready", "draw started"])
    session, _ = make_session([DRAWING], port=board)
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


def test_generation_error_is_reported_and_disarms():
    from tools.joyride_draw.imagegen import ImageGenerationError
    board = FakeBoard(statuses=["draw idle", "draw ready"])
    session, _ = make_session([ImageGenerationError("Gemini failed: 429 RESOURCE_EXHAUSTED")], port=board)
    assert handle_input("draw balloon", session) == "Gemini failed: 429 RESOURCE_EXHAUSTED"
    assert board.drawing_lines() == []


def test_empty_trace_is_reported():
    session, _ = make_session([[]])
    assert "trace" in handle_input("draw balloon", session)


def test_generates_exactly_once_per_draw():
    session, subjects = make_session([DRAWING, DRAWING])
    handle_input("draw balloon", session)
    assert subjects == ["balloon"]


def test_palette_command_finds_and_saves_patches():
    from PIL import Image
    from tools.joyride_draw.tests.test_palette import palette_image
    image, width, height = palette_image()
    session, _ = make_session()
    saved = []
    captured = []
    session.save_palette = saved.append
    session.wait_for_click = make_clicks(screen_point(1000, 500), screen_point(1000 + width, 500 + height))

    def fake_capture(left, top, capture_width, capture_height):
        captured.append((left, top, capture_width, capture_height))
        return image

    session.capture_region = fake_capture
    message = handle_input("palette", session)
    assert captured == [(1000, 500, width, height)]
    assert len(session.palette) == 8
    assert saved == [session.palette]
    assert "8" in message


def test_palette_command_hints_at_screen_recording_permission():
    from PIL import Image
    session, _ = make_session()
    session.wait_for_click = make_clicks(screen_point(0, 0), screen_point(100, 50))
    session.capture_region = lambda *area: Image.new("RGB", (200, 100), (30, 30, 30))
    message = handle_input("palette", session)
    assert "Screen Recording" in message
    assert session.palette == []


def test_usage_mentions_palette():
    session, _ = make_session()
    assert "palette" in handle_input("hello", session)


RED_PATCH = Patch((200, 30, 30), 1500, 300)
DARK_PATCH = Patch((10, 10, 10), 1400, 300)
COLORED_DRAWING = [
    ((210, 40, 30), [(0, 0), (10, 0)]),
    ((5, 5, 5), [(0, 10), (10, 10)]),
    ((190, 20, 20), [(0, 20), (10, 20)]),
]


def test_selects_each_palette_color_once_darkest_first():
    session, _ = make_session([COLORED_DRAWING])
    session.palette = [RED_PATCH, DARK_PATCH]
    assert handle_input("draw balloon", session) == "Done"
    lines = session.port.drawing_lines()
    click_dark = [b"PU\n", b"GO 1300 100\n", b"PD\n", b"PU\n"]
    click_red = [b"PU\n", b"GO 1400 100\n", b"PD\n", b"PU\n"]
    dark_at = next(i for i in range(len(lines)) if lines[i:i + 4] == click_dark)
    red_at = next(i for i in range(len(lines)) if lines[i:i + 4] == click_red)
    assert dark_at < red_at
    assert lines.count(b"GO 1400 100\n") == 1
    after_red = lines[red_at + 4:]
    assert after_red.count(b"PD\n") == 2


def test_asks_for_colored_image_only_with_a_palette():
    session, _ = make_session([DRAWING, DRAWING])
    handle_input("draw balloon", session)
    session.palette = [RED_PATCH, DARK_PATCH]
    handle_input("draw balloon", session)
    assert session.generated_colored == [False, True]


def test_no_palette_means_no_color_clicks():
    session, _ = make_session([COLORED_DRAWING])
    handle_input("draw balloon", session)
    assert session.port.drawing_lines().count(b"PD\n") == 3


def test_abort_during_color_click():
    board = FakeBoard(drawing_responses=[b"ok\n", b"ok\n", b"aborted\n"])
    session, _ = make_session([COLORED_DRAWING], port=board)
    session.palette = [RED_PATCH, DARK_PATCH]
    assert handle_input("draw balloon", session) == "Aborted"


def test_palette_reports_a_failed_screenshot_instead_of_crashing():
    from tools.joyride_draw.cursor import CaptureError
    session, _ = make_session()
    session.wait_for_click = make_clicks(screen_point(0, 0), screen_point(100, 50))

    def failing_capture(*area):
        raise CaptureError("could not create image from rect")

    session.capture_region = failing_capture
    assert "Screen Recording" in handle_input("palette", session)
    assert session.palette == []


def screen_with_palette(palette_left, palette_top):
    from PIL import Image
    from tools.joyride_draw.tests.test_palette import DENSITY, palette_image
    image, _, _ = palette_image()
    screen = Image.new("RGB", (800 * DENSITY, 400 * DENSITY), (34, 83, 146))
    screen.paste(image, (palette_left * DENSITY, palette_top * DENSITY))

    def capture(left, top, width, height):
        return screen.crop((left * DENSITY, top * DENSITY, (left + width) * DENSITY, (top + height) * DENSITY))

    return capture


def calibrated_palette(palette_left, palette_top):
    from tools.joyride_draw.tests.test_palette import palette_image
    _, width, height = palette_image()
    session, _ = make_session()
    session.save_palette = lambda patches: None
    session.wait_for_click = make_clicks(screen_point(palette_left, palette_top),
                                         screen_point(palette_left + width, palette_top + height))
    session.capture_region = screen_with_palette(palette_left, palette_top)
    handle_input("palette", session)
    return session.palette


def red_click_target(session):
    lines = session.port.drawing_lines()
    return next(lines[i + 1] for i in range(len(lines) - 3)
                if lines[i] == b"PU\n" and lines[i + 2] == b"PD\n" and lines[i + 3] == b"PU\n"
                and lines[i + 1].startswith(b"GO"))


def test_follows_a_palette_that_moved_since_calibration():
    from tools.joyride_draw.tests.test_palette import CELL_POINTS
    saved = calibrated_palette(300, 200)
    red = next(patch for patch in saved if patch.color == (200, 30, 30))
    session, _ = make_session([[((210, 40, 30), [(0, 0), (10, 0)])]])
    session.palette = saved
    session.capture_region = screen_with_palette(300 + CELL_POINTS, 200)
    assert handle_input("draw balloon", session) == "Done"
    origin_x, origin_y = session.port.drawing_lines()[0].split()[1:3]
    assert red_click_target(session) == f"GO {red.x + CELL_POINTS - int(origin_x)} {red.y - int(origin_y)}\n".encode()


def test_keeps_the_saved_palette_when_it_cannot_be_found():
    saved = calibrated_palette(300, 200)
    red = next(patch for patch in saved if patch.color == (200, 30, 30))
    session, _ = make_session([[((210, 40, 30), [(0, 0), (10, 0)])]])
    session.palette = saved
    assert handle_input("draw balloon", session) == "Done"
    origin_x, origin_y = session.port.drawing_lines()[0].split()[1:3]
    assert red_click_target(session) == f"GO {red.x - int(origin_x)} {red.y - int(origin_y)}\n".encode()


def test_slow_refusal_is_reported_before_asking_for_play():
    import time
    from tools.joyride_draw.imagegen import ImageGenerationError
    board = FakeBoard(statuses=["draw started"])
    session, _ = make_session(port=board)

    def slow_refusal(subject, colored):
        time.sleep(0.2)
        raise ImageGenerationError("Gemini returned no image")

    session.generate_drawing = slow_refusal
    assert handle_input("draw balloon", session) == "Gemini returned no image"
    assert b"ARM\n" not in board.written
