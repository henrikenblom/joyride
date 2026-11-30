import hashlib
import os
from io import BytesIO
from typing import Callable
from pathlib import Path

from google import genai
from google.genai import errors, types
from PIL import Image

from .trace import ColoredStroke, image_to_colored_strokes

API_KEY_FILE = Path.home() / ".config" / "joyride" / "gemini_api_key"
IMAGE_MODEL = "gemini-3.1-flash-lite-image"
CACHE_DIR = Path.home() / ".config" / "joyride" / "cache"
LAST_IMAGE_FILE = Path.home() / ".config" / "joyride" / "last_image.png"
LINE_ART_PROMPT = (
    "A simple black line drawing of {subject}, like a skilled player's doodle in a drawing guessing game. "
    "Thin, uniform black outlines on a pure white background. No shading, no fill, no gray, no color, no text. "
    "One centered subject with its most recognizable features, few clean lines."
)
COLOR_LINE_ART_PROMPT = (
    "A simple line drawing of {subject} with colored lines, like a skilled player's doodle in a drawing guessing game. "
    "Thin, uniform outlines in a few bold, flat colors that match the subject, on a pure white background. "
    "No fill, no shading, no gradients, no text. One centered subject with its most recognizable features, few clean lines."
)


class ImageGenerationError(Exception):
    pass


def load_api_key(path: Path = API_KEY_FILE) -> str:
    if path.exists():
        return path.read_text().strip()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise ImageGenerationError(f"Put your Gemini API key in {path}")
    return key


def line_art_prompt(subject: str, colored: bool) -> str:
    template = COLOR_LINE_ART_PROMPT if colored else LINE_ART_PROMPT
    return template.format(subject=subject)


def generate_line_art(subject: str, colored: bool, model: str = IMAGE_MODEL) -> Image.Image:
    client = genai.Client(api_key=load_api_key())
    try:
        response = client.models.generate_content(
            model=model,
            contents=[line_art_prompt(subject, colored)],
            config=types.GenerateContentConfig(
                response_modalities=["TEXT", "IMAGE"],
                image_config=types.ImageConfig(aspect_ratio="1:1"),
            ),
        )
    except errors.APIError as api_error:
        raise ImageGenerationError(f"Gemini failed: {api_error.code} {api_error.status}") from api_error
    for part in response.parts or []:
        if part.inline_data is not None and part.inline_data.data:
            return Image.open(BytesIO(part.inline_data.data))
    raise ImageGenerationError("Gemini returned no image")


def save_image(image: Image.Image, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    image.save(path)


def normalize_subject(subject: str) -> str:
    return " ".join(subject.lower().split())


def cache_path(subject: str, colored: bool, cache_dir: Path) -> Path:
    key = f"{IMAGE_MODEL}\n{line_art_prompt(subject, colored)}"
    return cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()}.png"


def cached_line_art(subject: str, colored: bool,
                    generate: Callable[[str, bool], Image.Image] = generate_line_art,
                    cache_dir: Path = CACHE_DIR) -> Image.Image:
    normalized = normalize_subject(subject)
    path = cache_path(normalized, colored, cache_dir)
    if path.exists():
        with Image.open(path) as cached:
            return cached.convert("RGB")
    image = generate(normalized, colored)
    save_image(image, path)
    return image


def generate_strokes(subject: str, colored: bool) -> list[ColoredStroke]:
    image = cached_line_art(subject, colored)
    save_image(image, LAST_IMAGE_FILE)
    return image_to_colored_strokes(image)
