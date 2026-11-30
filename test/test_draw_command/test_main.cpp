#include <unity.h>
#include "DrawCommand.h"

void setUp() {}
void tearDown() {}

void assertCommand(const char *line, const DrawCommandType type, const int16_t x, const int16_t y) {
    const DrawCommand command = parseDrawCommand(line);
    TEST_ASSERT_EQUAL_MESSAGE(static_cast<int>(type), static_cast<int>(command.type), line);
    TEST_ASSERT_EQUAL_INT16_MESSAGE(x, command.x, line);
    TEST_ASSERT_EQUAL_INT16_MESSAGE(y, command.y, line);
}

void assertInvalid(const char *line) {
    TEST_ASSERT_EQUAL_MESSAGE(static_cast<int>(DrawCommandType::INVALID),
                              static_cast<int>(parseDrawCommand(line).type), line);
}

void test_parses_bare_commands() {
    assertCommand("BEGIN", DrawCommandType::BEGIN, 0, 0);
    assertCommand("pu", DrawCommandType::PEN_UP, 0, 0);
    assertCommand("Pd", DrawCommandType::PEN_DOWN, 0, 0);
    assertCommand("END", DrawCommandType::END, 0, 0);
}

void test_parses_go() {
    assertCommand("GO 40 -25", DrawCommandType::GO, 40, -25);
}

void test_parses_dot() {
    assertCommand("dot -3 7", DrawCommandType::DOT, -3, 7);
}

void test_tolerates_whitespace() {
    assertCommand("  GO   1  2 \r", DrawCommandType::GO, 1, 2);
}

void test_rejects_garbage() {
    assertInvalid("");
    assertInvalid("FLY");
    assertInvalid("GO 1");
    assertInvalid("GO a b");
    assertInvalid("GO 1 2 3");
    assertInvalid("GO 99999 0");
    assertInvalid("BEGIN 1");
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_parses_bare_commands);
    RUN_TEST(test_parses_go);
    RUN_TEST(test_parses_dot);
    RUN_TEST(test_tolerates_whitespace);
    RUN_TEST(test_rejects_garbage);
    return UNITY_END();
}
