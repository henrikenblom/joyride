#include <unity.h>
#include <stdlib.h>
#include "LineStepper.h"

void setUp() {}
void tearDown() {}

struct Walk {
    int sumX;
    int sumY;
    int steps;
};

Walk walk(LineStepper &stepper) {
    Walk result = {0, 0, 0};
    int8_t deltaX = 0;
    int8_t deltaY = 0;
    while (stepper.nextStep(deltaX, deltaY)) {
        result.sumX += deltaX;
        result.sumY += deltaY;
        result.steps++;
    }
    return result;
}

void test_steps_sum_to_target() {
    LineStepper stepper;
    stepper.start(0, 0, 37, -11, 2);
    const Walk result = walk(stepper);
    TEST_ASSERT_EQUAL_INT(37, result.sumX);
    TEST_ASSERT_EQUAL_INT(-11, result.sumY);
}

void test_steps_respect_max() {
    LineStepper stepper;
    stepper.start(0, 0, 100, -73, 2);
    int8_t deltaX = 0;
    int8_t deltaY = 0;
    while (stepper.nextStep(deltaX, deltaY)) {
        TEST_ASSERT_LESS_OR_EQUAL_INT(2, abs(deltaX));
        TEST_ASSERT_LESS_OR_EQUAL_INT(2, abs(deltaY));
    }
}

void test_follows_straight_line() {
    LineStepper stepper;
    stepper.start(0, 0, 50, 20, 2);
    int x = 0;
    int y = 0;
    int8_t deltaX = 0;
    int8_t deltaY = 0;
    while (stepper.nextStep(deltaX, deltaY)) {
        x += deltaX;
        y += deltaY;
        const float idealY = x * 20.0f / 50.0f;
        TEST_ASSERT_FLOAT_WITHIN(1.0f, idealY, static_cast<float>(y));
    }
}

void test_zero_length_is_done() {
    LineStepper stepper;
    stepper.start(5, 5, 5, 5, 2);
    TEST_ASSERT_TRUE(stepper.isDone());
    int8_t deltaX = 0;
    int8_t deltaY = 0;
    TEST_ASSERT_FALSE(stepper.nextStep(deltaX, deltaY));
}

void test_step_count_is_minimal() {
    LineStepper stepper;
    stepper.start(0, 0, 10, 0, 2);
    TEST_ASSERT_EQUAL_INT(5, walk(stepper).steps);
}

void test_default_is_done() {
    LineStepper stepper;
    TEST_ASSERT_TRUE(stepper.isDone());
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_steps_sum_to_target);
    RUN_TEST(test_steps_respect_max);
    RUN_TEST(test_follows_straight_line);
    RUN_TEST(test_zero_length_is_done);
    RUN_TEST(test_step_count_is_minimal);
    RUN_TEST(test_default_is_done);
    return UNITY_END();
}
