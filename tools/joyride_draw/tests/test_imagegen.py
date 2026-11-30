import pytest

from tools.joyride_draw.imagegen import ImageGenerationError, Style, line_art_prompt, load_api_key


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
    prompt = line_art_prompt("a parrot", Style.COLORED_LINES)
    assert "a parrot" in prompt
    assert "colored lines" in prompt
    assert "white background" in prompt
    assert "no fill" in prompt.lower()


def test_black_and_white_prompt_has_no_color():
    prompt = line_art_prompt("a parrot", Style.LINES)
    assert "black" in prompt
    assert "no color" in prompt


def counting_generator(calls):
    from PIL import Image

    def generate(subject, style, colors=()):
        calls.append((subject, style))
        return Image.new("RGB", (8, 8), "white")

    return generate


def test_cache_reuses_image_for_the_same_prompt(tmp_path):
    from tools.joyride_draw.imagegen import cached_line_art
    calls = []
    generate = counting_generator(calls)
    first = cached_line_art("balloon", Style.LINES, generate, tmp_path)
    second = cached_line_art("balloon", Style.LINES, generate, tmp_path)
    assert calls == [("balloon", Style.LINES)]
    assert second.size == first.size


def test_cache_ignores_case_and_spacing(tmp_path):
    from tools.joyride_draw.imagegen import cached_line_art
    calls = []
    generate = counting_generator(calls)
    cached_line_art("Father  Christmas", Style.LINES, generate, tmp_path)
    cached_line_art(" father christmas ", Style.LINES, generate, tmp_path)
    assert len(calls) == 1


def test_colored_and_black_and_white_are_cached_separately(tmp_path):
    from tools.joyride_draw.imagegen import cached_line_art
    calls = []
    generate = counting_generator(calls)
    cached_line_art("balloon", Style.LINES, generate, tmp_path)
    cached_line_art("balloon", Style.COLORED_LINES, generate, tmp_path)
    assert calls == [("balloon", Style.LINES), ("balloon", Style.COLORED_LINES)]


def test_failed_generation_is_not_cached(tmp_path):
    from tools.joyride_draw.imagegen import cached_line_art
    calls = []

    def failing(subject, style, colors=()):
        calls.append(subject)
        raise ImageGenerationError("Gemini failed")

    for _ in range(2):
        with pytest.raises(ImageGenerationError):
            cached_line_art("balloon", Style.LINES, failing, tmp_path)
    assert len(calls) == 2


def test_filled_prompt_asks_for_flat_fills_with_dark_outlines():
    prompt = line_art_prompt("a parrot", Style.FILLED)
    assert "a parrot" in prompt
    assert "flat color" in prompt
    assert "outline" in prompt
    assert "About 12 to 15 shapes" in prompt
    assert "white background" in prompt


def test_prompt_lists_the_palette_colors_as_hex():
    prompt = line_art_prompt("a parrot", Style.FILLED, ((255, 0, 0), (0, 128, 255)))
    assert "#ff0000" in prompt and "#0080ff" in prompt
    assert "only" in prompt


def test_prompt_without_palette_is_unchanged():
    assert line_art_prompt("a parrot", Style.LINES, ()) == line_art_prompt("a parrot", Style.LINES)


def test_different_palettes_are_cached_separately(tmp_path):
    from tools.joyride_draw.imagegen import cached_line_art
    calls = []
    generate = counting_generator(calls)
    cached_line_art("balloon", Style.FILLED, generate, tmp_path, ((255, 0, 0),))
    cached_line_art("balloon", Style.FILLED, generate, tmp_path, ((0, 0, 255),))
    assert len(calls) == 2
