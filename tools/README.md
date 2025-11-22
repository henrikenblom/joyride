# BMP to Header Conversion Tool

## Overview

The `bmp2h.py` script converts monochrome BMP files to C header files suitable for use with the Adafruit GFX library on embedded displays like the SSD1306 OLED.

This tool was created based on the existing `bin2h.cmake` script but adapted specifically for:
- BMP file format parsing
- Monochrome (1-bit) bitmap handling
- Adafruit GFX library bitmap format
- PlatformIO project structure

## Usage

```bash
python3 tools/bmp2h.py <input.bmp> <output.h> <VARIABLE_NAME>
```

### Example

```bash
python3 tools/bmp2h.py resources/logo.bmp src/logo.h LOGO
```

This will generate `src/logo.h` with:
- `LOGO_WIDTH` - width constant
- `LOGO_HEIGHT` - height constant
- `LOGO[]` - byte array containing the bitmap data

## Requirements

- Python 3.x
- Input must be a 1-bit (monochrome) BMP file
- BMP dimensions should match your display (e.g., 128x32 for SSD1306)

## Creating a Monochrome BMP

To create a proper monochrome BMP file:

1. **Using GIMP:**
   - Create/open your image
   - Image → Mode → Indexed
   - Use 1-bit palette (black and white)
   - File → Export As → choose BMP
   - In BMP options, ensure "1 bit" color depth

2. **Using ImageMagick:**
   ```bash
   convert input.png -monochrome -type bilevel BMP3:output.bmp
   ```

3. **Using Photoshop:**
   - Image → Mode → Bitmap
   - Choose diffusion dither or threshold
   - Save as BMP with 1-bit depth

## Using the Generated Header

In your `main.cpp`:

```cpp
#include "logo.h"

void showLogo() {
    display.clearDisplay();
    display.drawBitmap(0, 0, LOGO, LOGO_WIDTH, LOGO_HEIGHT, SSD1306_WHITE);
    display.display();
}
```

## Troubleshooting

**Problem:** Generated bitmap displays as noise/garbage
- **Solution:** Ensure the BMP is truly 1-bit monochrome, not grayscale or indexed color

**Problem:** All pixel data is 0x00 or 0xFF
- **Solution:** The source BMP file is blank or entirely one color. Recreate the BMP with actual content.

**Problem:** Image appears inverted
- **Solution:** The script currently does NOT invert colors. If you need inversion, edit the script's `bmp_to_adafruit_gfx` function.
