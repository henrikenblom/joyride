#pragma once

#include <stdint.h>

class LineStepper {
public:
    void start(int16_t fromX, int16_t fromY, int16_t toX, int16_t toY, uint8_t maxStep);
    bool nextStep(int8_t &deltaX, int8_t &deltaY);
    bool isDone() const;

private:
    int32_t positionAlong(int32_t delta, int32_t step) const;

    int32_t totalX = 0;
    int32_t totalY = 0;
    int32_t stepCount = 0;
    int32_t stepsTaken = 0;
};
