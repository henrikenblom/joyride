import json

import pytest

from tools.joyride_draw import llm


def event(text):
    return json.dumps({"type": "stream_event", "event": {"type": "content_block_delta", "delta": {"type": "text_delta", "text": text}}})


def test_text_deltas_extracts_streamed_text():
    lines = [
        json.dumps({"type": "system", "subtype": "init"}),
        event("1,2 "),
        "not json",
        json.dumps({"type": "stream_event", "event": {"type": "message_stop"}}),
        event("3,4\n"),
        json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "1,2 3,4\n"}]}}),
    ]
    assert list(llm.text_deltas(lines)) == ["1,2 ", "3,4\n"]


class FakeProcess:
    def __init__(self, command, **kwargs):
        FakeProcess.command = command
        FakeProcess.kwargs = kwargs
        FakeProcess.killed = False
        self.stdout = iter([event("1,1 2,2\n"), event("3,3 4,4\n")])

    def poll(self):
        return None

    def kill(self):
        FakeProcess.killed = True

    def wait(self):
        return 0


@pytest.fixture(autouse=True)
def reply_file(tmp_path, monkeypatch):
    path = tmp_path / "joyride" / "last_reply.svg"
    monkeypatch.setattr(llm, "LAST_REPLY_FILE", path)
    return path


def test_stream_llm_saves_reply_when_closed(monkeypatch, reply_file):
    monkeypatch.setattr(llm.subprocess, "Popen", FakeProcess)
    stream = llm.stream_llm("draw a cat")
    list(stream)
    stream.close()
    assert reply_file.read_text() == "1,1 2,2\n3,3 4,4\n"


def test_stream_llm_runs_fast_cli_with_streaming(monkeypatch):
    monkeypatch.setattr(llm.subprocess, "Popen", FakeProcess)
    assert list(llm.stream_llm("draw a cat")) == ["1,1 2,2\n", "3,3 4,4\n"]
    command = FakeProcess.command
    assert command[:3] == ["claude", "-p", "draw a cat"]
    assert command[command.index("--tools") + 1] == ""
    assert command[command.index("--output-format") + 1] == "stream-json"
    for flag in ["--strict-mcp-config", "--no-session-persistence", "--system-prompt", "--verbose", "--include-partial-messages"]:
        assert flag in command
    assert FakeProcess.kwargs["stdin"] == llm.subprocess.DEVNULL
    assert json.loads(command[command.index("--settings") + 1]) == {"disableAllHooks": True}


def test_stream_llm_starts_cli_before_first_read(monkeypatch):
    FakeProcess.command = None
    monkeypatch.setattr(llm.subprocess, "Popen", FakeProcess)
    llm.stream_llm("draw a cat")
    assert FakeProcess.command is not None


def test_stream_llm_kills_cli_when_closed_before_reading(monkeypatch):
    monkeypatch.setattr(llm.subprocess, "Popen", FakeProcess)
    stream = llm.stream_llm("draw a cat")
    stream.close()
    assert FakeProcess.killed


def test_stream_llm_kills_cli_when_closed_early(monkeypatch):
    monkeypatch.setattr(llm.subprocess, "Popen", FakeProcess)
    stream = llm.stream_llm("draw a cat")
    next(stream)
    stream.close()
    assert FakeProcess.killed


def test_build_prompt_describes_compact_format():
    prompt = llm.build_drawing_prompt("airhockey")
    for expected in ["airhockey", "viewBox=\"-100 -100 200 200\"", "<path", "<circle", "80"]:
        assert expected in prompt
