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
    assertCommand("pu", DrawCommandType::PEN_UP, 0, 0);
    assertCommand("Pd", DrawCommandType::PEN_DOWN, 0, 0);
    assertCommand("END", DrawCommandType::END, 0, 0);
    assertCommand("arm", DrawCommandType::ARM, 0, 0);
    assertCommand("DISARM", DrawCommandType::DISARM, 0, 0);
}

void test_parses_begin_with_origin_and_screen() {
    const DrawCommand command = parseDrawCommand("begin 1720 720 3440 1440");
    TEST_ASSERT_EQUAL(static_cast<int>(DrawCommandType::BEGIN), static_cast<int>(command.type));
    TEST_ASSERT_EQUAL_INT16(1720, command.x);
    TEST_ASSERT_EQUAL_INT16(720, command.y);
    TEST_ASSERT_EQUAL_INT16(3440, command.width);
    TEST_ASSERT_EQUAL_INT16(1440, command.height);
}

void test_parses_go() {
    assertCommand("GO 40 -25", DrawCommandType::GO, 40, -25);
}

void test_parses_dot() {
    assertCommand("dot -3 7", DrawCommandType::DOT, -3, 7);
}

void test_parses_key() {
    assertCommand("KEY 102", DrawCommandType::KEY, 102, 0);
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
    assertInvalid("BEGIN");
    assertInvalid("BEGIN 1 2 3");
    assertInvalid("BEGIN 1 2 0 100");
    assertInvalid("BEGIN 1 2 100 -5");
    assertInvalid("BEGIN 1 2 3 4 5");
    assertInvalid("PU 1");
}

void test_recognizes_queries() {
    TEST_ASSERT_TRUE(isQuery("ID", "ID"));
    TEST_ASSERT_TRUE(isQuery(" id \r", "ID"));
    TEST_ASSERT_TRUE(isQuery("status", "STATUS"));
    TEST_ASSERT_FALSE(isQuery("IDX", "ID"));
    TEST_ASSERT_FALSE(isQuery("ID 1", "ID"));
    TEST_ASSERT_FALSE(isQuery("GO 1 2", "ID"));
    TEST_ASSERT_FALSE(isQuery("", "ID"));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_parses_bare_commands);
    RUN_TEST(test_parses_begin_with_origin_and_screen);
    RUN_TEST(test_parses_go);
    RUN_TEST(test_parses_key);
    RUN_TEST(test_parses_dot);
    RUN_TEST(test_tolerates_whitespace);
    RUN_TEST(test_rejects_garbage);
    RUN_TEST(test_recognizes_queries);
    return UNITY_END();
}
