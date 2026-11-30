#pragma once

#include <stdint.h>

enum class DrawCommandType { BEGIN, PEN_UP, PEN_DOWN, GO, DOT, END, INVALID };

struct DrawCommand {
    DrawCommandType type;
    int16_t x;
    int16_t y;
};

DrawCommand parseDrawCommand(const char *line);
