#include "AbsoluteMapping.h"

namespace {

constexpr int32_t ABSOLUTE_MAX = 32767;
constexpr int32_t ABSOLUTE_SPAN = 2 * ABSOLUTE_MAX;

int32_t clampToScreen(const int32_t point, const int32_t extent) {
    if (point < 0) {
        return 0;
    }
    return point > extent ? extent : point;
}

}

int16_t pointToAbsolute(const int32_t point, const int32_t extent) {
    const int32_t scaled = (clampToScreen(point, extent) * ABSOLUTE_SPAN + extent / 2) / extent;
    return static_cast<int16_t>(scaled - ABSOLUTE_MAX);
}
