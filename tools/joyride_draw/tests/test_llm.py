import subprocess

from tools.joyride_draw import llm


def test_ask_llm_runs_claude_without_tools_or_mcp_servers(monkeypatch):
    calls = []

    def fake_run(command, **kwargs):
        calls.append(command)
        return subprocess.CompletedProcess(command, 0, stdout="answer", stderr="")

    monkeypatch.setattr(llm.subprocess, "run", fake_run)
    assert llm.ask_llm("draw a cat") == "answer"
    command = calls[0]
    assert command[:3] == ["claude", "-p", "draw a cat"]
    assert command[command.index("--tools") + 1] == ""
    assert "--strict-mcp-config" in command
    assert "--no-session-persistence" in command
    assert "--system-prompt" in command
