#include "LineStepper.h"

#include <stdlib.h>

namespace {

int32_t divideRounded(const int32_t numerator, const int32_t denominator) {
    const int32_t half = denominator / 2;
    return numerator >= 0 ? (numerator + half) / denominator : -((-numerator + half) / denominator);
}

int32_t divideRoundingUp(const int32_t numerator, const int32_t denominator) {
    return (numerator + denominator - 1) / denominator;
}

}

void LineStepper::start(const int16_t fromX, const int16_t fromY, const int16_t toX, const int16_t toY,
                        const uint8_t maxStep) {
    totalX = toX - fromX;
    totalY = toY - fromY;
    const int32_t longestAxis = labs(totalX) > labs(totalY) ? labs(totalX) : labs(totalY);
    stepCount = divideRoundingUp(longestAxis, maxStep);
    stepsTaken = 0;
}

int32_t LineStepper::positionAlong(const int32_t delta, const int32_t step) const {
    return divideRounded(delta * step, stepCount);
}

bool LineStepper::nextStep(int8_t &deltaX, int8_t &deltaY) {
    if (isDone()) {
        return false;
    }
    const int32_t previous = stepsTaken++;
    deltaX = static_cast<int8_t>(positionAlong(totalX, stepsTaken) - positionAlong(totalX, previous));
    deltaY = static_cast<int8_t>(positionAlong(totalY, stepsTaken) - positionAlong(totalY, previous));
    return true;
}

bool LineStepper::isDone() const {
    return stepsTaken >= stepCount;
}
