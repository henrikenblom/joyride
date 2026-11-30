from pathlib import Path

MODE_FILE = Path.home() / ".config" / "joyride" / "mode"
PLAIN = "plain"
SKRIBBLIO = "skribblio"
MODES = (PLAIN, SKRIBBLIO)


def save_mode(mode: str, path: Path = MODE_FILE) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(mode)


def load_mode(path: Path = MODE_FILE) -> str:
    if not path.exists():
        return PLAIN
    saved = path.read_text().strip()
    return saved if saved in MODES else PLAIN
