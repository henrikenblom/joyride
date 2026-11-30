import hashlib
import os
from enum import Enum
from io import BytesIO
from typing import Callable
from pathlib import Path

from google import genai
from google.genai import errors, types
from PIL import Image

from .trace import Drawing, image_to_drawing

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

FILLED_PROMPT = (
    "A simple flat color cartoon of {subject}, like a skilled player's one-minute drawing in a drawing guessing game. "
    "About 12 to 15 shapes, each closed by a bold, uniform dark outline and filled with one flat color "
    "that matches the subject, on a pure white background. Keep the details that make it recognizable, "
    "like a face or key parts, but leave out tiny details, patterns, text, shading, gradients and textures. "
    "One centered subject."
)


class Style(Enum):
    LINES = LINE_ART_PROMPT
    COLORED_LINES = COLOR_LINE_ART_PROMPT
    FILLED = FILLED_PROMPT


Color = tuple[int, int, int]
PALETTE_SENTENCE = " Use only these exact colors: {colors}."


class ImageGenerationError(Exception):
    pass


def load_api_key(path: Path = API_KEY_FILE) -> str:
    if path.exists():
        return path.read_text().strip()
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise ImageGenerationError(f"Put your Gemini API key in {path}")
    return key


def hex_color(color: Color) -> str:
    return "#{:02x}{:02x}{:02x}".format(*color)


def palette_sentence(colors: tuple[Color, ...]) -> str:
    if not colors:
        return ""
    return PALETTE_SENTENCE.format(colors=", ".join(hex_color(color) for color in colors))


def line_art_prompt(subject: str, style: Style, colors: tuple[Color, ...] = ()) -> str:
    return style.value.format(subject=subject) + palette_sentence(colors)


def generate_line_art(subject: str, style: Style, colors: tuple[Color, ...] = (),
                      model: str = IMAGE_MODEL) -> Image.Image:
    client = genai.Client(api_key=load_api_key())
    try:
        response = client.models.generate_content(
            model=model,
            contents=[line_art_prompt(subject, style, colors)],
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


def cache_path(subject: str, style: Style, cache_dir: Path, colors: tuple[Color, ...] = ()) -> Path:
    key = f"{IMAGE_MODEL}\n{line_art_prompt(subject, style, colors)}"
    return cache_dir / f"{hashlib.sha256(key.encode()).hexdigest()}.png"


def cached_line_art(subject: str, style: Style,
                    generate: Callable[[str, Style, tuple[Color, ...]], Image.Image] = generate_line_art,
                    cache_dir: Path = CACHE_DIR, colors: tuple[Color, ...] = ()) -> Image.Image:
    normalized = normalize_subject(subject)
    path = cache_path(normalized, style, cache_dir, colors)
    if path.exists():
        with Image.open(path) as cached:
            return cached.convert("RGB")
    image = generate(normalized, style, colors)
    save_image(image, path)
    return image


def generate_drawing(subject: str, style: Style, colors: tuple[Color, ...] = ()) -> Drawing:
    image = cached_line_art(subject, style, colors=colors)
    save_image(image, LAST_IMAGE_FILE)
    return image_to_drawing(image)
