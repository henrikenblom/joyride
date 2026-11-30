#pragma once

#include <stdint.h>
#include "DrawCommand.h"
#include "LineStepper.h"

class DrawOutput {
public:
    virtual ~DrawOutput() = default;
    virtual void moveTo(int16_t absoluteX, int16_t absoluteY) = 0;
    virtual void setPen(bool down) = 0;
    virtual void tapKey(uint8_t key) = 0;
    virtual void respond(const char *response) = 0;
};

enum class DrawState { IDLE, READY, STARTED, DRAWING, ABORTED };

class DrawSession {
public:
    DrawSession(DrawOutput &output, uint8_t maxStep, unsigned long idlePenTimeoutMillis, uint8_t settleTicks);
    bool isBusy() const;
    void submitLine(const char *line, unsigned long nowMillis);
    void tick(unsigned long nowMillis);
    void abort();
    void start();
    void reset();
    DrawState state() const;

private:
    enum class ActionType { PEN_UP, PEN_DOWN, GOTO, TAP_KEY };

    struct Action {
        ActionType type;
        int16_t x;
        int16_t y;
    };

    static constexpr uint8_t MAX_ACTIONS = 6;

    void execute(const DrawCommand &command);
    void enqueue(ActionType type, int16_t x = 0, int16_t y = 0);
    void advance();
    bool isMoving() const;
    void startAction(const Action &action);
    void setPen(bool down);
    void changePen(bool down);
    void clearWork();
    void releaseIdlePen(unsigned long nowMillis);
    void setArmed(bool isArmed);
    bool isStartCommand(DrawCommandType type) const;
    void startDrawing(const DrawCommand &command);
    void moveCursorBy(int8_t deltaX, int8_t deltaY);

    DrawOutput &output;
    const uint8_t maxStep;
    const unsigned long idlePenTimeoutMillis;
    const uint8_t settleTicks;
    uint8_t settleTicksRemaining = 0;
    LineStepper stepper;
    Action actions[MAX_ACTIONS] = {};
    uint8_t actionCount = 0;
    uint8_t nextAction = 0;
    bool busy = false;
    bool aborted = false;
    bool armed = false;
    bool started = false;
    bool penDown = false;
    int16_t positionX = 0;
    int16_t positionY = 0;
    int16_t cursorX = 0;
    int16_t cursorY = 0;
    int16_t originX = 0;
    int16_t originY = 0;
    int16_t screenWidth = 1;
    int16_t screenHeight = 1;
    unsigned long lastActivityMillis = 0;
};
