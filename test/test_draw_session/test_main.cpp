#include <unity.h>
#include <string.h>
#include "DrawSession.h"
#include "AbsoluteMapping.h"

constexpr uint8_t MAX_STEP = 2;
constexpr unsigned long IDLE_TIMEOUT = 2000;
constexpr uint8_t SETTLE_TICKS = 3;
constexpr int MAX_EVENTS = 64;
constexpr int16_t ORIGIN_X = 1000;
constexpr int16_t ORIGIN_Y = 500;
constexpr int16_t SCREEN_WIDTH = 2000;
constexpr int16_t SCREEN_HEIGHT = 1000;
constexpr const char *BEGIN_LINE = "BEGIN 1000 500 2000 1000";

class FakeOutput : public DrawOutput {
public:
    int16_t absoluteX = 0;
    int16_t absoluteY = 0;
    int moveCount = 0;
    bool penEvents[MAX_EVENTS] = {};
    int penEventCount = 0;
    char lastResponse[32] = "";
    int responseCount = 0;
    uint8_t tappedKeys[MAX_EVENTS] = {};
    int tappedKeyCount = 0;

    void moveTo(const int16_t x, const int16_t y) override {
        absoluteX = x;
        absoluteY = y;
        moveCount++;
    }

    void setPen(const bool down) override {
        penEvents[penEventCount++] = down;
    }

    void tapKey(const uint8_t key) override {
        tappedKeys[tappedKeyCount++] = key;
    }

    void respond(const char *response) override {
        strncpy(lastResponse, response, sizeof(lastResponse) - 1);
        responseCount++;
    }

    bool penIsDown() const {
        return penEventCount > 0 && penEvents[penEventCount - 1];
    }
};

FakeOutput *output;
DrawSession *session;
unsigned long now;

void setUp() {
    output = new FakeOutput();
    session = new DrawSession(*output, MAX_STEP, IDLE_TIMEOUT, SETTLE_TICKS);
    now = 0;
}

void tearDown() {
    delete session;
    delete output;
}

void assertAt(const int16_t x, const int16_t y) {
    TEST_ASSERT_EQUAL_INT16(pointToAbsolute(ORIGIN_X + x, SCREEN_WIDTH), output->absoluteX);
    TEST_ASSERT_EQUAL_INT16(pointToAbsolute(ORIGIN_Y + y, SCREEN_HEIGHT), output->absoluteY);
}

void submit(const char *line) {
    session->submitLine(line, now);
}

void runUntilIdle() {
    while (session->isBusy()) {
        session->tick(now);
    }
}

void submitAndRun(const char *line) {
    submit(line);
    runUntilIdle();
}

void test_begin_responds_ok() {
    submit(BEGIN_LINE);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    TEST_ASSERT_FALSE(session->isBusy());
}

void test_begin_moves_to_origin() {
    submit(BEGIN_LINE);
    assertAt(0, 0);
}

void test_go_with_pen_down_moves_to_target_then_ok() {
    submitAndRun(BEGIN_LINE);
    submitAndRun("PD");
    TEST_ASSERT_TRUE(output->penIsDown());
    const int responsesBefore = output->responseCount;
    submit("GO 10 -4");
    TEST_ASSERT_TRUE(session->isBusy());
    TEST_ASSERT_EQUAL_INT(responsesBefore, output->responseCount);
    runUntilIdle();
    assertAt(10, -4);
    TEST_ASSERT_EQUAL_INT(responsesBefore + 1, output->responseCount);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
}

void test_go_is_absolute_from_origin() {
    submitAndRun(BEGIN_LINE);
    submitAndRun("GO 10 0");
    submitAndRun("GO 10 5");
    assertAt(10, 5);
}

void test_dot_presses_and_releases() {
    submitAndRun(BEGIN_LINE);
    const int penEventsBefore = output->penEventCount;
    submitAndRun("DOT 3 3");
    TEST_ASSERT_EQUAL_INT(penEventsBefore + 3, output->penEventCount);
    TEST_ASSERT_FALSE(output->penEvents[penEventsBefore]);
    TEST_ASSERT_TRUE(output->penEvents[penEventsBefore + 1]);
    TEST_ASSERT_FALSE(output->penEvents[penEventsBefore + 2]);
    assertAt(3, 3);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
}

void test_end_returns_to_origin_with_pen_up() {
    submitAndRun(BEGIN_LINE);
    submitAndRun("PD");
    submitAndRun("GO 20 -8");
    submitAndRun("END");
    TEST_ASSERT_FALSE(output->penIsDown());
    assertAt(0, 0);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
}

void test_bad_command_responds_err() {
    submit("FLY");
    TEST_ASSERT_EQUAL_STRING("err bad command", output->lastResponse);
}

void test_abort_mid_go_releases_pen_and_stops() {
    submitAndRun(BEGIN_LINE);
    submitAndRun("PD");
    submit("GO 100 0");
    session->tick(now);
    session->tick(now);
    session->tick(now);
    session->abort();
    TEST_ASSERT_FALSE(output->penIsDown());
    TEST_ASSERT_EQUAL_STRING("aborted", output->lastResponse);
    TEST_ASSERT_FALSE(session->isBusy());
    const int movesAfterAbort = output->moveCount;
    session->tick(now);
    TEST_ASSERT_EQUAL_INT(movesAfterAbort, output->moveCount);
    TEST_ASSERT_EQUAL(static_cast<int>(DrawState::ABORTED), static_cast<int>(session->state()));
}

void test_aborted_rejects_until_begin() {
    submitAndRun(BEGIN_LINE);
    session->abort();
    submitAndRun("GO 1 1");
    TEST_ASSERT_EQUAL_STRING("aborted", output->lastResponse);
    const int movesWhileAborted = output->moveCount;
    submitAndRun("GO 2 2");
    TEST_ASSERT_EQUAL_INT(movesWhileAborted, output->moveCount);
    submitAndRun(BEGIN_LINE);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    submitAndRun("GO 1 1");
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    assertAt(1, 1);
}

void test_abort_while_idle_aborts_next_command() {
    session->abort();
    TEST_ASSERT_EQUAL_INT(0, output->responseCount);
    submitAndRun("PD");
    TEST_ASSERT_EQUAL_STRING("aborted", output->lastResponse);
    TEST_ASSERT_FALSE(output->penIsDown());
}

void test_idle_timeout_releases_pen() {
    submitAndRun("PD");
    now = 1999;
    session->tick(now);
    TEST_ASSERT_TRUE(output->penIsDown());
    now = 2000;
    session->tick(now);
    TEST_ASSERT_FALSE(output->penIsDown());
}

void test_long_go_keeps_pen_down_after_finishing() {
    submitAndRun("PD");
    submit("GO 1000 0");
    while (session->isBusy()) {
        now += 10;
        session->tick(now);
    }
    session->tick(now);
    TEST_ASSERT_TRUE(output->penIsDown());
}

void test_go_settles_at_target_before_ok() {
    submitAndRun(BEGIN_LINE);
    submit("GO 4 0");
    session->tick(now);
    session->tick(now);
    assertAt(4, 0);
    const int responsesAtTarget = output->responseCount;
    for (int tick = 0; tick < SETTLE_TICKS - 1; tick++) {
        session->tick(now);
    }
    TEST_ASSERT_EQUAL_INT(responsesAtTarget, output->responseCount);
    session->tick(now);
    TEST_ASSERT_EQUAL_INT(responsesAtTarget + 1, output->responseCount);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
}

void assertPenChangeSettles(const char *line, const bool expectedPen) {
    const int responsesBefore = output->responseCount;
    submit(line);
    TEST_ASSERT_EQUAL(expectedPen, output->penEvents[output->penEventCount - 1]);
    for (int tick = 0; tick < SETTLE_TICKS - 1; tick++) {
        session->tick(now);
    }
    TEST_ASSERT_EQUAL_INT(responsesBefore, output->responseCount);
    session->tick(now);
    TEST_ASSERT_EQUAL_INT(responsesBefore + 1, output->responseCount);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
}

void test_pen_down_settles_before_ok() {
    submitAndRun(BEGIN_LINE);
    assertPenChangeSettles("PD", true);
}

void test_pen_up_settles_before_ok() {
    submitAndRun(BEGIN_LINE);
    submitAndRun("PD");
    assertPenChangeSettles("PU", false);
}

void test_key_taps_once_and_settles_before_ok() {
    submitAndRun(BEGIN_LINE);
    const int responsesBefore = output->responseCount;
    submit("KEY 102");
    TEST_ASSERT_EQUAL_INT(1, output->tappedKeyCount);
    TEST_ASSERT_EQUAL_UINT8('f', output->tappedKeys[0]);
    for (int tick = 0; tick < SETTLE_TICKS - 1; tick++) {
        session->tick(now);
    }
    TEST_ASSERT_EQUAL_INT(responsesBefore, output->responseCount);
    session->tick(now);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    TEST_ASSERT_EQUAL_INT(1, output->tappedKeyCount);
}

void test_key_is_rejected_while_aborted() {
    submitAndRun(BEGIN_LINE);
    session->abort();
    submitAndRun("KEY 102");
    TEST_ASSERT_EQUAL_INT(0, output->tappedKeyCount);
    TEST_ASSERT_EQUAL_STRING("aborted", output->lastResponse);
}

void test_reset_releases_pen() {
    submitAndRun("PD");
    const int responsesBefore = output->responseCount;
    session->reset();
    TEST_ASSERT_FALSE(output->penIsDown());
    TEST_ASSERT_EQUAL(static_cast<int>(DrawState::IDLE), static_cast<int>(session->state()));
    TEST_ASSERT_EQUAL_INT(responsesBefore, output->responseCount);
}

void test_state_is_drawing_while_busy() {
    submitAndRun(BEGIN_LINE);
    submit("GO 50 0");
    TEST_ASSERT_EQUAL(static_cast<int>(DrawState::DRAWING), static_cast<int>(session->state()));
}

void assertState(const DrawState expected) {
    TEST_ASSERT_EQUAL(static_cast<int>(expected), static_cast<int>(session->state()));
}

void test_arm_waits_for_start() {
    submit("ARM");
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    assertState(DrawState::READY);
    session->start();
    assertState(DrawState::STARTED);
}

void test_start_is_ignored_unless_armed() {
    session->start();
    assertState(DrawState::IDLE);
}

void test_begin_clears_started() {
    submit("ARM");
    session->start();
    submitAndRun(BEGIN_LINE);
    assertState(DrawState::IDLE);
}

void test_disarm_returns_to_idle() {
    submit("ARM");
    submit("DISARM");
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    assertState(DrawState::IDLE);
    session->start();
    assertState(DrawState::IDLE);
}

void test_abort_while_ready_aborts() {
    submit("ARM");
    session->abort();
    assertState(DrawState::ABORTED);
}

void test_arm_clears_previous_abort() {
    session->abort();
    submit("ARM");
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    assertState(DrawState::READY);
}

void test_reset_disarms() {
    submit("ARM");
    session->reset();
    assertState(DrawState::IDLE);
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_begin_responds_ok);
    RUN_TEST(test_begin_moves_to_origin);
    RUN_TEST(test_go_with_pen_down_moves_to_target_then_ok);
    RUN_TEST(test_go_is_absolute_from_origin);
    RUN_TEST(test_dot_presses_and_releases);
    RUN_TEST(test_end_returns_to_origin_with_pen_up);
    RUN_TEST(test_bad_command_responds_err);
    RUN_TEST(test_abort_mid_go_releases_pen_and_stops);
    RUN_TEST(test_aborted_rejects_until_begin);
    RUN_TEST(test_abort_while_idle_aborts_next_command);
    RUN_TEST(test_idle_timeout_releases_pen);
    RUN_TEST(test_long_go_keeps_pen_down_after_finishing);
    RUN_TEST(test_go_settles_at_target_before_ok);
    RUN_TEST(test_reset_releases_pen);
    RUN_TEST(test_arm_waits_for_start);
    RUN_TEST(test_start_is_ignored_unless_armed);
    RUN_TEST(test_begin_clears_started);
    RUN_TEST(test_disarm_returns_to_idle);
    RUN_TEST(test_abort_while_ready_aborts);
    RUN_TEST(test_arm_clears_previous_abort);
    RUN_TEST(test_reset_disarms);
    RUN_TEST(test_state_is_drawing_while_busy);
    RUN_TEST(test_pen_down_settles_before_ok);
    RUN_TEST(test_pen_up_settles_before_ok);
    RUN_TEST(test_key_taps_once_and_settles_before_ok);
    RUN_TEST(test_key_is_rejected_while_aborted);
    return UNITY_END();
}
