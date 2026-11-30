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


def counting_generator(calls):
    from PIL import Image

    def generate(subject, colored):
        calls.append((subject, colored))
        return Image.new("RGB", (8, 8), "white")

    return generate


def test_cache_reuses_image_for_the_same_prompt(tmp_path):
    from tools.joyride_draw.imagegen import cached_line_art
    calls = []
    generate = counting_generator(calls)
    first = cached_line_art("balloon", False, generate, tmp_path)
    second = cached_line_art("balloon", False, generate, tmp_path)
    assert calls == [("balloon", False)]
    assert second.size == first.size


def test_cache_ignores_case_and_spacing(tmp_path):
    from tools.joyride_draw.imagegen import cached_line_art
    calls = []
    generate = counting_generator(calls)
    cached_line_art("Father  Christmas", False, generate, tmp_path)
    cached_line_art(" father christmas ", False, generate, tmp_path)
    assert len(calls) == 1


def test_colored_and_black_and_white_are_cached_separately(tmp_path):
    from tools.joyride_draw.imagegen import cached_line_art
    calls = []
    generate = counting_generator(calls)
    cached_line_art("balloon", False, generate, tmp_path)
    cached_line_art("balloon", True, generate, tmp_path)
    assert calls == [("balloon", False), ("balloon", True)]


def test_failed_generation_is_not_cached(tmp_path):
    from tools.joyride_draw.imagegen import cached_line_art
    calls = []

    def failing(subject, colored):
        calls.append(subject)
        raise ImageGenerationError("Gemini failed")

    for _ in range(2):
        with pytest.raises(ImageGenerationError):
            cached_line_art("balloon", False, failing, tmp_path)
    assert len(calls) == 2
