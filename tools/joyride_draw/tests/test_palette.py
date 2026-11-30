from PIL import Image, ImageDraw

from tools.joyride_draw.palette import Patch, detect_patches, load_palette, nearest_patch, save_palette

GRID_COLORS = [
    [(0, 0, 0), (128, 128, 128), (200, 30, 30), (255, 140, 0)],
    [(255, 255, 255), (30, 160, 60), (30, 60, 220), (250, 230, 40)],
]
CELL_POINTS = 20
DENSITY = 2


def palette_image(partial=False):
    width_points = 4 * CELL_POINTS + 10
    height_points = 2 * CELL_POINTS + 10
    image = Image.new("RGB", (width_points * DENSITY, height_points * DENSITY), (192, 192, 192))
    draw = ImageDraw.Draw(image)
    for row, colors in enumerate(GRID_COLORS):
        for column, color in enumerate(colors):
            left = (5 + column * CELL_POINTS) * DENSITY
            top = (5 + row * CELL_POINTS) * DENSITY
            draw.rectangle([left, top, left + (CELL_POINTS - 2) * DENSITY - 1, top + (CELL_POINTS - 2) * DENSITY - 1], fill=color)
    if partial:
        draw.rectangle([image.width - 12, 0, image.width - 1, 30], fill=(255, 0, 255))
    return image, width_points, height_points


def test_detects_every_patch_with_its_color():
    image, width, height = palette_image()
    patches = detect_patches(image, 1000, 500, width, height)
    assert sorted(patch.color for patch in patches) == sorted(color for row in GRID_COLORS for color in row)


def test_patch_centers_are_screen_points():
    image, width, height = palette_image()
    patches = {patch.color: patch for patch in detect_patches(image, 1000, 500, width, height)}
    red = patches[(200, 30, 30)]
    assert abs(red.x - (1000 + 5 + 2 * CELL_POINTS + 9)) <= 1
    assert abs(red.y - (500 + 5 + 9)) <= 1


def test_ignores_patches_cut_by_the_capture_edge():
    image, width, height = palette_image(partial=True)
    colors = [patch.color for patch in detect_patches(image, 0, 0, width, height)]
    assert (255, 0, 255) not in colors
    assert len(colors) == 8


def test_plain_image_has_no_patches():
    assert detect_patches(Image.new("RGB", (200, 100), (40, 90, 160)), 0, 0, 100, 50) == []


def test_nearest_patch_matches_by_appearance():
    patches = [Patch((200, 30, 30), 1, 1), Patch((255, 140, 0), 2, 2), Patch((0, 0, 0), 3, 3)]
    assert nearest_patch((220, 50, 40), patches).color == (200, 30, 30)
    assert nearest_patch((20, 20, 20), patches).color == (0, 0, 0)


def test_nearest_patch_never_picks_white():
    patches = [Patch((255, 255, 255), 1, 1), Patch((128, 128, 128), 2, 2)]
    assert nearest_patch((250, 250, 250), patches).color == (128, 128, 128)


def test_nearest_patch_without_patches():
    assert nearest_patch((1, 2, 3), []) is None


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "joyride" / "palette.json"
    patches = [Patch((1, 2, 3), 10, 20), Patch((4, 5, 6), 30, 40)]
    save_palette(patches, path)
    assert load_palette(path) == patches


def test_load_without_file_gives_empty_palette(tmp_path):
    assert load_palette(tmp_path / "missing.json") == []


def bordered_palette_image():
    border = 3
    columns, rows = 4, 2
    image = Image.new("RGB", (columns * CELL_POINTS * DENSITY, rows * CELL_POINTS * DENSITY), (0, 0, 0))
    draw = ImageDraw.Draw(image)
    for row, colors in enumerate(GRID_COLORS):
        for column, color in enumerate(colors):
            left = column * CELL_POINTS * DENSITY + border
            top = row * CELL_POINTS * DENSITY + border
            size = CELL_POINTS * DENSITY - 2 * border
            draw.rectangle([left, top, left + size - 1, top + size - 1], fill=color)
    return image


def test_finds_black_patch_merged_with_dark_borders_and_rows_cut_by_the_edge():
    image = bordered_palette_image()
    cut = image.crop((0, 0, image.width, image.height - 8))
    width = image.width // DENSITY
    height = cut.height // DENSITY
    colors = sorted(patch.color for patch in detect_patches(cut, 0, 0, width, height))
    assert colors == sorted(color for row in GRID_COLORS for color in row)


JSPAINT_LIKE = [Patch(color, index, 0) for index, color in enumerate([
    (0, 0, 0), (128, 128, 128), (192, 192, 192), (255, 255, 255), (129, 0, 7), (255, 0, 24),
    (128, 127, 27), (255, 253, 64), (255, 254, 139), (255, 0, 128), (255, 0, 250), (255, 122, 73),
    (0, 66, 126), (0, 132, 250), (0, 128, 24),
])]


def test_bright_yellow_is_not_mistaken_for_white():
    assert nearest_patch((240, 210, 90), JSPAINT_LIKE).color in {(255, 253, 64), (255, 254, 139)}


def test_muted_pink_matches_a_pink_not_gray():
    assert nearest_patch((205, 115, 145), JSPAINT_LIKE).color == (255, 0, 128)


def test_grayish_lines_still_match_gray():
    assert nearest_patch((120, 118, 125), JSPAINT_LIKE).color == (128, 128, 128)
    assert nearest_patch((25, 20, 20), JSPAINT_LIKE).color == (0, 0, 0)


def test_muted_blue_matches_blue():
    assert nearest_patch((50, 120, 180), JSPAINT_LIKE).color in {(0, 66, 126), (0, 132, 250)}


def test_orange_matches_orange_not_brown():
    palette = JSPAINT_LIKE + [Patch((129, 61, 14), 99, 0)]
    assert nearest_patch((240, 150, 50), palette).color == (255, 122, 73)
    assert nearest_patch((130, 80, 40), palette).color == (129, 61, 14)


def gapless_tight_palette():
    columns, rows, cell = 13, 2, 24
    colors = [[((column * 19) % 256, (row * 120 + column * 7) % 256, (column * 53) % 256) for column in range(columns)]
              for row in range(rows)]
    image = Image.new("RGB", (columns * cell, rows * cell))
    draw = ImageDraw.Draw(image)
    for row, row_colors in enumerate(colors):
        for column, color in enumerate(row_colors):
            draw.rectangle([column * cell, row * cell, (column + 1) * cell - 1, (row + 1) * cell - 1], fill=color)
    return image.crop((3, 1, image.width - 2, image.height - 1)), colors


def test_finds_gapless_patches_cropped_inside_the_outer_cells():
    image, colors = gapless_tight_palette()
    patches = detect_patches(image, 0, 0, image.width, image.height)
    assert sorted(patch.color for patch in patches) == sorted(color for row in colors for color in row)


def test_a_small_stray_square_does_not_hide_the_palette():
    image, colors = gapless_tight_palette()
    ImageDraw.Draw(image).rectangle([100, 15, 107, 22], fill=(250, 250, 250))
    patches = detect_patches(image, 0, 0, image.width, image.height)
    assert len(patches) >= 25
