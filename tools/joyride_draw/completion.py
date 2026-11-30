import readline

COMMANDS = ("calibrate", "draw", "mode", "palette", "quit", "size")


def command_matches(text: str) -> list[str]:
    return [f"{command} " for command in COMMANDS if command.startswith(text)]


def complete(text: str, state: int) -> str | None:
    if readline.get_begidx() > 0:
        return None
    matches = command_matches(text)
    return matches[state] if state < len(matches) else None


def tab_binding() -> str:
    if "libedit" in (readline.__doc__ or ""):
        return "bind ^I rl_complete"
    return "tab: complete"


def enable_line_editing() -> None:
    readline.set_completer(complete)
    readline.set_completer_delims(" ")
    readline.parse_and_bind(tab_binding())
