#include <unity.h>
#include <string.h>
#include "DrawSession.h"

constexpr uint8_t MAX_STEP = 2;
constexpr unsigned long IDLE_TIMEOUT = 2000;
constexpr uint8_t SETTLE_TICKS = 3;
constexpr int MAX_EVENTS = 64;

class FakeOutput : public DrawOutput {
public:
    int x = 0;
    int y = 0;
    int moveCount = 0;
    bool penEvents[MAX_EVENTS] = {};
    int penEventCount = 0;
    char lastResponse[32] = "";
    int responseCount = 0;

    void move(const int8_t deltaX, const int8_t deltaY) override {
        x += deltaX;
        y += deltaY;
        moveCount++;
    }

    void setPen(const bool down) override {
        penEvents[penEventCount++] = down;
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
    submit("BEGIN");
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    TEST_ASSERT_FALSE(session->isBusy());
}

void test_go_with_pen_down_moves_to_target_then_ok() {
    submitAndRun("BEGIN");
    submitAndRun("PD");
    TEST_ASSERT_TRUE(output->penIsDown());
    const int responsesBefore = output->responseCount;
    submit("GO 10 -4");
    TEST_ASSERT_TRUE(session->isBusy());
    TEST_ASSERT_EQUAL_INT(responsesBefore, output->responseCount);
    runUntilIdle();
    TEST_ASSERT_EQUAL_INT(10, output->x);
    TEST_ASSERT_EQUAL_INT(-4, output->y);
    TEST_ASSERT_EQUAL_INT(responsesBefore + 1, output->responseCount);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
}

void test_go_is_absolute_from_origin() {
    submitAndRun("BEGIN");
    submitAndRun("GO 10 0");
    submitAndRun("GO 10 5");
    TEST_ASSERT_EQUAL_INT(10, output->x);
    TEST_ASSERT_EQUAL_INT(5, output->y);
}

void test_dot_presses_and_releases() {
    submitAndRun("BEGIN");
    const int penEventsBefore = output->penEventCount;
    submitAndRun("DOT 3 3");
    TEST_ASSERT_EQUAL_INT(penEventsBefore + 3, output->penEventCount);
    TEST_ASSERT_FALSE(output->penEvents[penEventsBefore]);
    TEST_ASSERT_TRUE(output->penEvents[penEventsBefore + 1]);
    TEST_ASSERT_FALSE(output->penEvents[penEventsBefore + 2]);
    TEST_ASSERT_EQUAL_INT(3, output->x);
    TEST_ASSERT_EQUAL_INT(3, output->y);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
}

void test_end_returns_to_origin_with_pen_up() {
    submitAndRun("BEGIN");
    submitAndRun("PD");
    submitAndRun("GO 20 -8");
    submitAndRun("END");
    TEST_ASSERT_FALSE(output->penIsDown());
    TEST_ASSERT_EQUAL_INT(0, output->x);
    TEST_ASSERT_EQUAL_INT(0, output->y);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
}

void test_bad_command_responds_err() {
    submit("FLY");
    TEST_ASSERT_EQUAL_STRING("err bad command", output->lastResponse);
}

void test_abort_mid_go_releases_pen_and_stops() {
    submitAndRun("BEGIN");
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
    submitAndRun("BEGIN");
    session->abort();
    submitAndRun("GO 1 1");
    TEST_ASSERT_EQUAL_STRING("aborted", output->lastResponse);
    TEST_ASSERT_EQUAL_INT(0, output->moveCount);
    submitAndRun("BEGIN");
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    submitAndRun("GO 1 1");
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
    TEST_ASSERT_EQUAL_INT(1, output->x);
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
    submitAndRun("BEGIN");
    submit("GO 4 0");
    session->tick(now);
    session->tick(now);
    TEST_ASSERT_EQUAL_INT(4, output->x);
    const int responsesAtTarget = output->responseCount;
    for (int tick = 0; tick < SETTLE_TICKS - 1; tick++) {
        session->tick(now);
    }
    TEST_ASSERT_EQUAL_INT(responsesAtTarget, output->responseCount);
    session->tick(now);
    TEST_ASSERT_EQUAL_INT(responsesAtTarget + 1, output->responseCount);
    TEST_ASSERT_EQUAL_STRING("ok", output->lastResponse);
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
    submitAndRun("BEGIN");
    submit("GO 50 0");
    TEST_ASSERT_EQUAL(static_cast<int>(DrawState::DRAWING), static_cast<int>(session->state()));
}

int main() {
    UNITY_BEGIN();
    RUN_TEST(test_begin_responds_ok);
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
    RUN_TEST(test_state_is_drawing_while_busy);
    return UNITY_END();
}
