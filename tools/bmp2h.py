#!/usr/bin/env python3
"""
Convert monochrome BMP to C header file for Adafruit GFX library.
Based on the bin2h.cmake script but adapted for BMP format and Adafruit GFX.
"""

import sys
import os
from pathlib import Path


def read_bmp(filepath):
    """Read a monochrome BMP file and extract bitmap data."""
    with open(filepath, 'rb') as f:
        # Read BMP header
        bmp_type = f.read(2)
        if bmp_type != b'BM':
            raise ValueError("Not a valid BMP file")

        # Skip file size, reserved fields
        f.seek(10)
        pixel_offset = int.from_bytes(f.read(4), 'little')

        # Read DIB header
        f.seek(18)
        width = int.from_bytes(f.read(4), 'little')
        height = int.from_bytes(f.read(4), 'little')

        # Skip to bits per pixel
        f.seek(28)
        bits_per_pixel = int.from_bytes(f.read(2), 'little')

        if bits_per_pixel != 1:
            raise ValueError(f"BMP must be 1-bit monochrome (got {bits_per_pixel}-bit)")

        # Read pixel data
        f.seek(pixel_offset)
        pixel_data = f.read()

    return width, height, pixel_data


def bmp_to_adafruit_gfx(width, height, bmp_data):
    """Convert BMP pixel data to Adafruit GFX format."""
    # Calculate row size in BMP (padded to 4 bytes)
    bmp_row_size = ((width + 31) // 32) * 4

    # Calculate output size (Adafruit GFX format)
    gfx_row_size = (width + 7) // 8
    output_size = gfx_row_size * height

    output = bytearray(output_size)

    # BMP stores rows bottom-to-top, we need top-to-bottom
    for y in range(height):
        bmp_y = height - 1 - y
        bmp_row_offset = bmp_y * bmp_row_size
        gfx_row_offset = y * gfx_row_size

        for x in range(width):
            byte_index = x // 8
            bit_index = 7 - (x % 8)

            # Read from BMP
            bmp_byte = bmp_data[bmp_row_offset + byte_index]
            bmp_bit = (bmp_byte >> bit_index) & 1

            # Invert: BMP 0=white, 1=black -> Display 0=off/black, 1=on/white
            # So BMP white (0) should become display white (1)
            if bmp_bit == 0:  # White in BMP -> set bit (white on display)
                output_byte_index = gfx_row_offset + byte_index
                output[output_byte_index] |= (1 << bit_index)

    return bytes(output)


def generate_header(variable_name, width, height, data, output_file):
    """Generate C header file in Adafruit GFX format."""
    # Convert to hex string with proper formatting
    hex_values = []
    for i, byte in enumerate(data):
        if i > 0:
            hex_values.append(", ")
            if i % 16 == 0:
                hex_values.append("\n  ")
        hex_values.append(f"0x{byte:02X}")

    hex_string = "".join(hex_values)

    # Generate header content
    header = f"""#pragma once

// Generated from BMP file
// Image size: {width}x{height} pixels

constexpr int {variable_name}_WIDTH = {width};
constexpr int {variable_name}_HEIGHT = {height};

const unsigned char {variable_name}[] = {{
  {hex_string}
}};
"""

    with open(output_file, 'w') as f:
        f.write(header)


def main():
    if len(sys.argv) != 4:
        print("Usage: bmp2h.py <input.bmp> <output.h> <VARIABLE_NAME>")
        sys.exit(1)

    input_file = sys.argv[1]
    output_file = sys.argv[2]
    variable_name = sys.argv[3].upper()

    try:
        # Read BMP file
        width, height, bmp_data = read_bmp(input_file)
        print(f"Read BMP: {width}x{height} pixels")

        # Convert to Adafruit GFX format
        gfx_data = bmp_to_adafruit_gfx(width, height, bmp_data)

        # Generate header file
        generate_header(variable_name, width, height, gfx_data, output_file)
        print(f"Generated header: {output_file}")

    except Exception as e:
        print(f"Error: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
