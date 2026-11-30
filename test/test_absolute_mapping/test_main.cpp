#include <unity.h>
#include "AbsoluteMapping.h"

void setUp() {}
void tearDown() {}

void test_maps_edges_to_extremes() {
    TEST_ASSERT_EQUAL_INT16(-32767, pointToAbsolute(0, 3440));
    TEST_ASSERT_EQUAL_INT16(32767, pointToAbsolute(3440, 3440));
}

void test_maps_center_to_zero() {
    TEST_ASSERT_EQUAL_INT16(0, pointToAbsolute(1720, 3440));
}

void test_matches_measured_macos_mapping() {
    TEST_ASSERT_INT16_WITHIN(20, 10000, pointToAbsolute(2245, 3440));
    TEST_ASSERT_INT16_WITHIN(46, -20000, pointToAbsolute(280, 1440));
}

void test_clamps_outside_screen() {
    TEST_ASSERT_EQUAL_INT16(-32767, pointToAbsolute(-50, 1440));
    TEST_ASSERT_EQUAL_INT16(32767, pointToAbsolute(2000, 1440));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_maps_edges_to_extremes);
    RUN_TEST(test_maps_center_to_zero);
    RUN_TEST(test_matches_measured_macos_mapping);
    RUN_TEST(test_clamps_outside_screen);
    return UNITY_END();
}
