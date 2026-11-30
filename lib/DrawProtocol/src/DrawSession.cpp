#include "DrawSession.h"
#include "AbsoluteMapping.h"

namespace {

constexpr const char *RESPONSE_OK = "ok";
constexpr const char *RESPONSE_BAD_COMMAND = "err bad command";
constexpr const char *RESPONSE_ABORTED = "aborted";
constexpr int16_t DOT_WIGGLE = 1;

}

DrawSession::DrawSession(DrawOutput &output, const uint8_t maxStep, const unsigned long idlePenTimeoutMillis,
                         const uint8_t settleTicks)
    : output(output), maxStep(maxStep), idlePenTimeoutMillis(idlePenTimeoutMillis), settleTicks(settleTicks) {}

bool DrawSession::isBusy() const {
    return busy;
}

DrawState DrawSession::state() const {
    if (aborted) {
        return DrawState::ABORTED;
    }
    if (busy || penDown) {
        return DrawState::DRAWING;
    }
    if (started) {
        return DrawState::STARTED;
    }
    if (armed) {
        return DrawState::READY;
    }
    return DrawState::IDLE;
}

void DrawSession::submitLine(const char *line, const unsigned long nowMillis) {
    lastActivityMillis = nowMillis;
    const DrawCommand command = parseDrawCommand(line);
    if (aborted && !isStartCommand(command.type)) {
        output.respond(RESPONSE_ABORTED);
        return;
    }
    if (command.type == DrawCommandType::INVALID) {
        output.respond(RESPONSE_BAD_COMMAND);
        return;
    }
    if (command.type == DrawCommandType::ARM || command.type == DrawCommandType::DISARM) {
        aborted = false;
        setArmed(command.type == DrawCommandType::ARM);
        output.respond(RESPONSE_OK);
        return;
    }
    execute(command);
}

bool DrawSession::isStartCommand(const DrawCommandType type) const {
    return type == DrawCommandType::BEGIN || type == DrawCommandType::ARM;
}

void DrawSession::setArmed(const bool isArmed) {
    armed = isArmed;
    started = false;
}

void DrawSession::start() {
    if (armed) {
        started = true;
    }
}

void DrawSession::execute(const DrawCommand &command) {
    clearWork();
    switch (command.type) {
        case DrawCommandType::BEGIN:
            startDrawing(command);
            enqueue(ActionType::PEN_UP);
            break;
        case DrawCommandType::PEN_UP:
            enqueue(ActionType::PEN_UP);
            break;
        case DrawCommandType::PEN_DOWN:
            enqueue(ActionType::PEN_DOWN);
            break;
        case DrawCommandType::GO:
            enqueue(ActionType::GOTO, command.x, command.y);
            break;
        case DrawCommandType::DOT:
            enqueue(ActionType::PEN_UP);
            enqueue(ActionType::GOTO, command.x, command.y);
            enqueue(ActionType::PEN_DOWN);
            enqueue(ActionType::GOTO, static_cast<int16_t>(command.x + DOT_WIGGLE), command.y);
            enqueue(ActionType::GOTO, command.x, command.y);
            enqueue(ActionType::PEN_UP);
            break;
        case DrawCommandType::KEY:
            enqueue(ActionType::TAP_KEY, command.x);
            break;
        case DrawCommandType::END:
            enqueue(ActionType::PEN_UP);
            enqueue(ActionType::GOTO, 0, 0);
            break;
        default:
            break;
    }
    busy = true;
    advance();
}

void DrawSession::startDrawing(const DrawCommand &command) {
    aborted = false;
    setArmed(false);
    originX = command.x;
    originY = command.y;
    screenWidth = command.width;
    screenHeight = command.height;
    positionX = 0;
    positionY = 0;
    cursorX = 0;
    cursorY = 0;
    moveCursorBy(0, 0);
}

void DrawSession::moveCursorBy(const int8_t deltaX, const int8_t deltaY) {
    cursorX = static_cast<int16_t>(cursorX + deltaX);
    cursorY = static_cast<int16_t>(cursorY + deltaY);
    output.moveTo(pointToAbsolute(originX + cursorX, screenWidth), pointToAbsolute(originY + cursorY, screenHeight));
}

void DrawSession::enqueue(const ActionType type, const int16_t x, const int16_t y) {
    actions[actionCount++] = {type, x, y};
}

bool DrawSession::isMoving() const {
    return !stepper.isDone() || settleTicksRemaining > 0;
}

void DrawSession::advance() {
    while (!isMoving()) {
        if (nextAction == actionCount) {
            busy = false;
            output.respond(RESPONSE_OK);
            return;
        }
        startAction(actions[nextAction++]);
    }
}

void DrawSession::startAction(const Action &action) {
    switch (action.type) {
        case ActionType::PEN_UP:
            changePen(false);
            break;
        case ActionType::PEN_DOWN:
            changePen(true);
            break;
        case ActionType::GOTO:
            stepper.start(positionX, positionY, action.x, action.y, maxStep);
            settleTicksRemaining = stepper.isDone() ? 0 : settleTicks;
            positionX = action.x;
            positionY = action.y;
            break;
        case ActionType::TAP_KEY:
            output.tapKey(static_cast<uint8_t>(action.x));
            settleTicksRemaining = settleTicks;
            break;
    }
}

void DrawSession::tick(const unsigned long nowMillis) {
    if (!busy) {
        releaseIdlePen(nowMillis);
        return;
    }
    lastActivityMillis = nowMillis;
    int8_t deltaX = 0;
    int8_t deltaY = 0;
    if (stepper.nextStep(deltaX, deltaY)) {
        moveCursorBy(deltaX, deltaY);
    } else if (settleTicksRemaining > 0) {
        settleTicksRemaining--;
    }
    advance();
}

void DrawSession::releaseIdlePen(const unsigned long nowMillis) {
    if (penDown && nowMillis - lastActivityMillis >= idlePenTimeoutMillis) {
        setPen(false);
    }
}

void DrawSession::abort() {
    if (busy) {
        output.respond(RESPONSE_ABORTED);
    }
    clearWork();
    setPen(false);
    setArmed(false);
    aborted = true;
}

void DrawSession::reset() {
    clearWork();
    setPen(false);
    setArmed(false);
    aborted = false;
}

void DrawSession::changePen(const bool down) {
    const bool changed = penDown != down;
    setPen(down);
    if (changed) {
        settleTicksRemaining = settleTicks;
    }
}

void DrawSession::setPen(const bool down) {
    penDown = down;
    output.setPen(down);
}

void DrawSession::clearWork() {
    stepper = LineStepper();
    settleTicksRemaining = 0;
    actionCount = 0;
    nextAction = 0;
    busy = false;
}
