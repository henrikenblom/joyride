import pytest

from tools.joyride_draw.imagegen import ImageGenerationError, load_api_key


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
