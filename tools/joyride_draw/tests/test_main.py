import json

from tools.joyride_draw.__main__ import Session, handle_input
from tools.joyride_draw.cursor import CursorError, ScreenPosition
from tools.joyride_draw.llm import build_drawing_prompt
from tools.joyride_draw.tests.test_link import FakePort

VALID_DRAWING = json.dumps({"strokes": [[[-100, 0], [100, 0]]]})


def make_session(llm_answers, port=None):
    answers = list(llm_answers)
    prompts = []

    def fake_llm(prompt):
        prompts.append(prompt)
        return answers.pop(0)

    session = Session(ask_llm=fake_llm, port=port or FakePort([b"ok\n"] * 20),
                      locate_cursor=lambda: ScreenPosition(x=100, y=200, width=3440, height=1440))
    return session, prompts


def test_size_command_updates_session():
    session, _ = make_session([])
    handle_input("size: 100 250", session)
    assert (session.width, session.height) == (100, 250)


def test_size_command_rejects_bad_input():
    session, _ = make_session([])
    before = (session.width, session.height)
    message = handle_input("size: x", session)
    assert message
    assert (session.width, session.height) == before


def test_draw_retries_once_on_bad_json():
    session, prompts = make_session(["nope", VALID_DRAWING])
    message = handle_input("draw: balloon", session)
    assert len(prompts) == 2
    assert message == "Done"
    assert session.port.written[0] == b"BEGIN 100 200 3440 1440\n"


def test_draw_gives_up_after_second_bad_json():
    session, prompts = make_session(["nope", "still nope"])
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


def test_quit_returns_none():
    session, _ = make_session([])
    assert handle_input("quit", session) is None


def test_unknown_input_explains_usage():
    session, _ = make_session([])
    assert "draw:" in handle_input("hello", session)


def test_build_prompt_mentions_subject_grid_and_limit():
    prompt = build_drawing_prompt("airhockey")
    for expected in ["airhockey", "-100", "100", "400", "detail", "curve"]:
        assert expected in prompt
