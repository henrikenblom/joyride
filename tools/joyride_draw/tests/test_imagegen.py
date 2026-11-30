import pytest

from tools.joyride_draw.imagegen import ImageGenerationError, line_art_prompt, load_api_key


def test_reads_key_from_file(tmp_path):
    path = tmp_path / "gemini_api_key"
    path.write_text("secret\n")
    assert load_api_key(path) == "secret"


def test_falls_back_to_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "from-env")
    assert load_api_key(tmp_path / "missing") == "from-env"


def test_explains_where_to_put_the_key(tmp_path, monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    with pytest.raises(ImageGenerationError, match="gemini_api_key"):
        load_api_key(tmp_path / "gemini_api_key")


def test_colored_prompt_asks_for_colored_lines_on_white():
    prompt = line_art_prompt("a parrot", colored=True)
    assert "a parrot" in prompt
    assert "colored lines" in prompt
    assert "white background" in prompt
    assert "no fill" in prompt.lower()


def test_black_and_white_prompt_has_no_color():
    prompt = line_art_prompt("a parrot", colored=False)
    assert "black" in prompt
    assert "no color" in prompt
