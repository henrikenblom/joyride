#include <Arduino.h>
#include "HID-Project.h"
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <FlashStorage.h>
#include "clsPCA9555.h"
#include "Wire.h"
#include "logo.h"
#include "DrawSession.h"

constexpr int SCREEN_WIDTH = 128;
constexpr int SCREEN_HEIGHT = 32;
constexpr int OLED_RESET = -1;
constexpr unsigned long DOUBLE_TAP_WINDOW_MILLIS = 300;
constexpr unsigned long LONG_PRESS_DURATION_MILLIS = 2000;
constexpr unsigned long DISPLAY_DIM_TIMEOUT_MILLIS = 60000;
constexpr unsigned long DISPLAY_OFF_TIMEOUT_MILLIS = 120000;
constexpr int16_t GAMEPAD_MAX = 32767;
constexpr unsigned long MOUSE_MOVE_INTERVAL_MILLIS = 10;
constexpr unsigned long MOUSE_ACCELERATION_STEP_MILLIS = 150;
constexpr unsigned long MOUSE_ACCELERATION_GRACE_MILLIS = 250;
constexpr float MOUSE_MIN_SPEED = 1.0f;
constexpr float MOUSE_MAX_SPEED = 12.0f;
constexpr uint8_t MOUSE_SPEED_LEVEL_MIN = 1;
constexpr uint8_t MOUSE_SPEED_LEVEL_MAX = 9;
constexpr uint8_t MOUSE_SPEED_LEVEL_DEFAULT = 5;
constexpr unsigned long SETTINGS_SAVE_DELAY_MILLIS = 3000;
constexpr uint8_t DRAW_MAX_STEP = 4;
constexpr unsigned long DRAW_TICK_INTERVAL_MILLIS = 4;
constexpr uint8_t DRAW_SETTLE_TICKS = 5;
constexpr unsigned long DRAW_IDLE_PEN_TIMEOUT_MILLIS = 2000;
constexpr size_t SERIAL_LINE_MAX = 64;
constexpr unsigned long SERIAL_BAUD_RATE = 115200;
constexpr const char *DEVICE_ID = "joyride";
constexpr unsigned long USB_REENUMERATION_DELAY_MILLIS = 500;
constexpr uint16_t DOWN_MASK = 0b0000000000000100;
constexpr uint16_t FIRE_MASK = 0b0000000000000010;
constexpr uint16_t SWITCH3_MASK = 0b0000001000000000;
constexpr uint16_t MODE_SWITCH_MASK = 0b0000100000000000;
constexpr uint16_t LEFT_MASK = 0b0000000000010000;
constexpr uint16_t RIGHT_MASK = 0b0000000001000000;
constexpr uint16_t UP_MASK = 0b0000000000000001;
constexpr uint16_t SPEED_DOWN_MASK = 0b0000010000000000;
constexpr uint16_t SPEED_UP_MASK = 0b0000001000000000;
constexpr uint16_t SPECIAL1_MASK = 0b0001000000000000;
constexpr uint16_t SPECIAL2_MASK = 0b0010000000000000;
constexpr uint16_t DIRECTION_MASK = UP_MASK | DOWN_MASK | LEFT_MASK | RIGHT_MASK;
constexpr int GND_PIN = 5;
constexpr int MAX_PIN = 11;
constexpr uint8_t PCA9555_ADDRESS = 0x20;
constexpr uint8_t PCA9555_INPUT_REGISTER = 0x00;
constexpr uint8_t PCA9555_INPUT_BYTES = 2;
constexpr uint16_t INPUT_PIN_MASK = ((1 << (MAX_PIN + 1)) - 1) & ~(1 << GND_PIN);

enum Mode {
    KEYBOARD = 0,
    GAMEPAD = 1,
    BOOT_KEYBOARD = 2,
    MOUSE = 3,
    DRAW = 4,
    MODE_COUNT = 5
};

struct Settings {
    bool valid;
    Mode mode;
    uint8_t mouseSpeedLevel;
};

FlashStorage(settingsStorage, Settings);

class AbsoluteMouseDrawOutput : public DrawOutput {
public:
    void moveTo(const int16_t absoluteX, const int16_t absoluteY) override {
        AbsoluteMouse.moveTo(absoluteX, absoluteY);
    }

    void setPen(const bool down) override {
        if (down) {
            AbsoluteMouse.press(MOUSE_LEFT);
        } else {
            AbsoluteMouse.release(MOUSE_LEFT);
        }
    }

    void tapKey(const uint8_t key) override {
        Keyboard.write(key);
    }

    void respond(const char *response) override {
        SerialUSB.println(response);
    }
};

struct Point {
    int16_t x;
    int16_t y;
};

Adafruit_SSD1306 display;
bool displayInitialized = false;
PCA9555 ioport(PCA9555_ADDRESS);
bool pca9555Initialized = false;
unsigned long loopStartTime;
bool displayUpdatedAtLeastOnce = false;
uint16_t currentInput = 0;
uint16_t lastInput = 0;
uint16_t lastHardwareInput = 0;
Mode currentMode = KEYBOARD;
bool modeSwitchWasPressed = false;
unsigned long lastUpPressTime = 0;
unsigned long lastDownPressTime = 0;
bool lastUpState = false;
bool lastDownState = false;
unsigned long fireButtonTotalMillis = 0;
unsigned long fireButtonPressStartTime = 0;
bool fireButtonWasPressed = false;
unsigned long directionActivationCount = 0;
unsigned long fireButtonActivationCount = 0;
bool switch3WasPressed = false;
unsigned long switch3PressStartTime = 0;
unsigned long lastInputActivityTime = 0;
bool displayDimmed = false;
bool displayOff = false;
unsigned long mouseMoveStartTime = 0;
unsigned long lastMouseMoveTime = 0;
unsigned long lastDirectionHeldTime = 0;
uint8_t mouseSpeedLevel = MOUSE_SPEED_LEVEL_DEFAULT;
float mouseRemainderX = 0.0f;
float mouseRemainderY = 0.0f;
AbsoluteMouseDrawOutput drawOutput;
DrawSession drawSession(drawOutput, DRAW_MAX_STEP, DRAW_IDLE_PEN_TIMEOUT_MILLIS, DRAW_SETTLE_TICKS);
unsigned long lastDrawTickTime = 0;
DrawState lastShownDrawState = DrawState::IDLE;
char serialLine[SERIAL_LINE_MAX];
size_t serialLineLength = 0;
bool serialLineOverflowed = false;
bool settingsSavePending = false;
unsigned long settingsChangedTime = 0;

Point rotate90Degrees(const int16_t x, const int16_t y, const int16_t times) {
    int16_t resultX = x;
    int16_t resultY = y;

    for (int16_t i = 0; i < times; i++) {
        const int16_t tempX = resultX;
        resultX = static_cast<int16_t>(-resultY);
        resultY = tempX;
    }

    return {resultX, resultY};
}

void drawArrowAtAngle(const int16_t centerX,
                      const int16_t centerY,
                      const int16_t arrowSize,
                      const int16_t spacing,
                      const int16_t degrees,
                      const bool pressed) {
    const auto rotations = static_cast<int16_t>(degrees / 90);

    constexpr int16_t tipLocalX = 0;
    const auto tipLocalY = static_cast<int16_t>(-(arrowSize + spacing));
    const auto leftLocalX = static_cast<int16_t>(-arrowSize);
    const auto leftLocalY = static_cast<int16_t>(-spacing);
    const auto rightLocalX = arrowSize;
    const auto rightLocalY = static_cast<int16_t>(-spacing);

    const Point tip = rotate90Degrees(tipLocalX, tipLocalY, rotations);
    const Point left = rotate90Degrees(leftLocalX, leftLocalY, rotations);
    const Point right = rotate90Degrees(rightLocalX, rightLocalY, rotations);

    const auto tipX = static_cast<int16_t>(centerX + tip.x);
    const auto tipY = static_cast<int16_t>(centerY + tip.y);
    const auto leftX = static_cast<int16_t>(centerX + left.x);
    const auto leftY = static_cast<int16_t>(centerY + left.y);
    const auto rightX = static_cast<int16_t>(centerX + right.x);
    const auto rightY = static_cast<int16_t>(centerY + right.y);

    if (pressed) {
        display.fillTriangle(tipX, tipY, leftX, leftY, rightX, rightY, SSD1306_WHITE);
    } else {
        display.drawTriangle(tipX, tipY, leftX, leftY, rightX, rightY, SSD1306_WHITE);
    }
}

void drawUpArrow(const int16_t centerX,
                 const int16_t centerY,
                 const int16_t arrowSize,
                 const int16_t spacing,
                 const bool pressed) {
    drawArrowAtAngle(centerX, centerY, arrowSize, spacing, 0, pressed);
}

void drawDownArrow(const int16_t centerX,
                   const int16_t centerY,
                   const int16_t arrowSize,
                   const int16_t spacing,
                   const bool pressed) {
    drawArrowAtAngle(centerX, centerY, arrowSize, spacing, 180, pressed);
}

void drawLeftArrow(const int16_t centerX,
                   const int16_t centerY,
                   const int16_t arrowSize,
                   const int16_t spacing,
                   const bool pressed) {
    drawArrowAtAngle(centerX, centerY, arrowSize, spacing, 270, pressed);
}

void drawRightArrow(const int16_t centerX,
                    const int16_t centerY,
                    const int16_t arrowSize,
                    const int16_t spacing,
                    const bool pressed) {
    drawArrowAtAngle(centerX, centerY, arrowSize, spacing, 90, pressed);
}

void drawFireButton(const int16_t centerX,
                    const int16_t centerY,
                    const int16_t radius,
                    const bool pressed) {
    if (pressed) {
        display.fillCircle(centerX, centerY, radius, SSD1306_WHITE);
    } else {
        display.drawCircle(centerX, centerY, radius, SSD1306_WHITE);
    }
}

const char *getDrawStateText() {
    switch (drawSession.state()) {
        case DrawState::READY: return "Ready";
        case DrawState::STARTED: return "Starting";
        case DrawState::DRAWING: return "Drawing";
        case DrawState::ABORTED: return "Aborted";
        default: return "Idle";
    }
}

const char *getModeText() {
    switch (currentMode) {
        case KEYBOARD: return "Keyboard";
        case GAMEPAD: return "Gamepad";
        case BOOT_KEYBOARD: return "Boot KB";
        case MOUSE: return "Mouse";
        case DRAW: return "Draw";
        default: return "Unknown";
    }
}

unsigned long getTotalFireButtonTime() {
    unsigned long total = fireButtonTotalMillis;
    if (fireButtonWasPressed) {
        total += millis() - fireButtonPressStartTime;
    }
    return total;
}

void displayStatistics() {
    display.setCursor(0, 8);
    display.print("Fire: ");
    display.println(fireButtonActivationCount);
    display.print("      ");
    display.print(getTotalFireButtonTime() / 1000);
    display.println("s");
    display.print("Dirs: ");
    display.println(directionActivationCount);
}

void updateDisplayPowerState() {
    if (!displayInitialized) {
        return;
    }

    const unsigned long timeSinceLastActivity = millis() - lastInputActivityTime;

    if (timeSinceLastActivity >= DISPLAY_OFF_TIMEOUT_MILLIS) {
        if (!displayOff) {
            display.clearDisplay();
            display.display();
            displayOff = true;
            displayDimmed = false;
        }
    } else if (timeSinceLastActivity >= DISPLAY_DIM_TIMEOUT_MILLIS) {
        if (!displayDimmed) {
            display.dim(true);
            displayDimmed = true;
            displayOff = false;
        }
    } else {
        if (displayDimmed || displayOff) {
            display.dim(false);
            displayDimmed = false;
            displayOff = false;
        }
    }
}

void printModeLine() {
    display.print("Mode: ");
    display.print(getModeText());
    if (currentMode == MOUSE) {
        display.print(" x");
        display.print(mouseSpeedLevel);
    }
    display.println();
}

void drawControlIndicator() {
    constexpr int16_t controlCenterX = 110;
    constexpr int16_t controlCenterY = 16;
    constexpr int16_t arrowSize = 6;
    constexpr int16_t arrowSpacing = 8;
    constexpr int16_t fireButtonRadius = 3;

    drawUpArrow(controlCenterX, controlCenterY, arrowSize, arrowSpacing, lastInput & UP_MASK);
    drawDownArrow(controlCenterX, controlCenterY, arrowSize, arrowSpacing, lastInput & DOWN_MASK);
    drawLeftArrow(controlCenterX, controlCenterY, arrowSize, arrowSpacing, lastInput & LEFT_MASK);
    drawRightArrow(controlCenterX, controlCenterY, arrowSize, arrowSpacing, lastInput & RIGHT_MASK);
    drawFireButton(controlCenterX, controlCenterY, fireButtonRadius, lastInput & FIRE_MASK);
}

void drawAbortSymbol() {
    constexpr int16_t symbolSize = 6;
    constexpr int16_t symbolX = (SCREEN_WIDTH - symbolSize) / 2;
    constexpr int16_t symbolY = SCREEN_HEIGHT - symbolSize;
    display.fillRect(symbolX, symbolY, symbolSize, symbolSize, SSD1306_WHITE);
}

void drawPlaySymbol() {
    constexpr int16_t symbolSize = 6;
    constexpr int16_t symbolLeft = SCREEN_WIDTH - symbolSize;
    constexpr int16_t symbolTop = SCREEN_HEIGHT - symbolSize;
    display.fillTriangle(symbolLeft, symbolTop,
                         symbolLeft, SCREEN_HEIGHT - 1,
                         SCREEN_WIDTH - 1, symbolTop + symbolSize / 2,
                         SSD1306_WHITE);
}

void displayDrawStatus() {
    display.print("Stat: ");
    display.println(getDrawStateText());
    if (drawSession.state() == DrawState::DRAWING) {
        drawAbortSymbol();
    }
    if (drawSession.state() == DrawState::READY) {
        drawPlaySymbol();
    }
}

void updateDisplay() {
    if (!displayInitialized || displayOff) {
        return;
    }

    display.clearDisplay();
    display.setCursor(0, 0);
    printModeLine();
    if (currentMode == DRAW) {
        displayDrawStatus();
    } else {
        drawControlIndicator();
        displayStatistics();
    }
    display.display();
}

bool isWithinDoubleTapWindow(const unsigned long lastPressTime) {
    return millis() - lastPressTime < DOUBLE_TAP_WINDOW_MILLIS;
}

bool isPressed(const uint16_t input, const uint16_t mask) {
    return input & mask;
}

bool hasOtherInputsActive(const uint16_t input, const uint16_t excludeMask) {
    return (input & ~excludeMask) != 0;
}

void handleUpDoubleTap() {
    const bool currentUpState = isPressed(currentInput, UP_MASK);

    if (currentUpState && !lastUpState) {
        if (!hasOtherInputsActive(currentInput, UP_MASK) && isWithinDoubleTapWindow(lastUpPressTime)) {
            currentInput |= SPECIAL1_MASK;
            lastUpPressTime = 0;
        } else {
            lastUpPressTime = millis();
        }
    }

    lastUpState = currentUpState;
}

void handleDownDoubleTap() {
    const bool currentDownState = isPressed(currentInput, DOWN_MASK);

    if (currentDownState && !lastDownState) {
        if (!hasOtherInputsActive(currentInput, DOWN_MASK) && isWithinDoubleTapWindow(lastDownPressTime)) {
            currentInput |= SPECIAL2_MASK;
            lastDownPressTime = 0;
        } else {
            lastDownPressTime = millis();
        }
    }

    lastDownState = currentDownState;
}

void saveSettings() {
    Settings settings{};
    settings.valid = true;
    settings.mode = currentMode;
    settings.mouseSpeedLevel = mouseSpeedLevel;
    settingsStorage.write(settings);
    settingsSavePending = false;
}

void scheduleSettingsSave() {
    settingsSavePending = true;
    settingsChangedTime = millis();
}

void savePendingSettings() {
    if (settingsSavePending && millis() - settingsChangedTime >= SETTINGS_SAVE_DELAY_MILLIS) {
        saveSettings();
    }
}

bool isValidMouseSpeedLevel(const uint8_t level) {
    return level >= MOUSE_SPEED_LEVEL_MIN && level <= MOUSE_SPEED_LEVEL_MAX;
}

void loadSettings() {
    const Settings settings = settingsStorage.read();
    if (!settings.valid) {
        return;
    }
    if (settings.mode < MODE_COUNT) {
        currentMode = settings.mode;
    }
    if (isValidMouseSpeedLevel(settings.mouseSpeedLevel)) {
        mouseSpeedLevel = settings.mouseSpeedLevel;
    }
}

void toggleMode() {
    if (currentMode == DRAW) {
        drawSession.reset();
    }
    currentMode = static_cast<Mode>((currentMode + 1) % MODE_COUNT);
    saveSettings();
}

void changeMouseSpeedLevel(const int8_t step) {
    const int newLevel = constrain(mouseSpeedLevel + step, MOUSE_SPEED_LEVEL_MIN, MOUSE_SPEED_LEVEL_MAX);
    if (newLevel == mouseSpeedLevel) {
        return;
    }
    mouseSpeedLevel = static_cast<uint8_t>(newLevel);
    scheduleSettingsSave();
}

bool wasJustPressed(const uint16_t mask) {
    return (currentInput & mask) && !(lastInput & mask);
}

void handleMouseSpeedButtons() {
    if (currentMode != MOUSE) {
        return;
    }
    if (wasJustPressed(SPEED_UP_MASK)) {
        changeMouseSpeedLevel(1);
    }
    if (wasJustPressed(SPEED_DOWN_MASK)) {
        changeMouseSpeedLevel(-1);
    }
}

void handleDrawButtons() {
    if (currentMode != DRAW) {
        return;
    }
    if (wasJustPressed(SPEED_DOWN_MASK)) {
        drawSession.abort();
    }
    if (wasJustPressed(SPEED_UP_MASK)) {
        drawSession.start();
    }
}

void resetStats() {
    fireButtonTotalMillis = 0;
    fireButtonActivationCount = 0;
    fireButtonPressStartTime = millis();
    directionActivationCount = 0;
}

void handleModeSwitch() {
    const bool modeSwitchPressed = isPressed(currentInput, MODE_SWITCH_MASK);

    if (modeSwitchPressed && !modeSwitchWasPressed) {
        toggleMode();
        if (displayInitialized) {
            updateDisplay();
        }
    }
    modeSwitchWasPressed = modeSwitchPressed;
}

void handleSwitch3() {
    const bool switch3Pressed = isPressed(currentInput, SWITCH3_MASK);

    if (switch3Pressed && !switch3WasPressed) {
        switch3PressStartTime = millis();
    } else if (switch3Pressed && switch3WasPressed) {
        if (millis() - switch3PressStartTime >= LONG_PRESS_DURATION_MILLIS) {
            resetStats();
            if (displayInitialized) {
                updateDisplay();
            }
            switch3PressStartTime = millis();
        }
    }
    switch3WasPressed = switch3Pressed;
}

void setKeyState(const uint16_t mask, const KeyboardKeycode key) {
    if (currentMode == BOOT_KEYBOARD) {
        if (lastInput & mask) {
            BootKeyboard.add(key);
        } else {
            BootKeyboard.remove(key);
        }
    } else {
        if (lastInput & mask) {
            Keyboard.add(key);
        } else {
            Keyboard.remove(key);
        }
    }
}

void sendKeyboardOutput() {
    setKeyState(UP_MASK, KEY_UP_ARROW);
    setKeyState(DOWN_MASK, KEY_DOWN_ARROW);
    setKeyState(LEFT_MASK, KEY_LEFT_ARROW);
    setKeyState(RIGHT_MASK, KEY_RIGHT_ARROW);
    setKeyState(FIRE_MASK, KEY_SPACE);
    setKeyState(SPECIAL1_MASK, KEY_E);
    setKeyState(SPECIAL2_MASK, KEY_Q);

    if (currentMode == BOOT_KEYBOARD) {
        BootKeyboard.send();
    } else {
        Keyboard.send();
    }
}

bool gamepadStateChanged(const int16_t xAxis, const int16_t yAxis, const uint8_t buttons,
                         const int16_t lastXAxis, const int16_t lastYAxis, const uint8_t lastButtons) {
    return xAxis != lastXAxis || yAxis != lastYAxis || buttons != lastButtons;
}

void sendGamepadOutput() {
    static int16_t lastXAxis = 0;
    static int16_t lastYAxis = 0;
    static uint8_t lastButtons = 0;

    int16_t xAxis = 0;
    int16_t yAxis = 0;
    uint8_t buttons = 0;

    if (lastInput & LEFT_MASK) xAxis = -GAMEPAD_MAX;
    if (lastInput & RIGHT_MASK) xAxis = GAMEPAD_MAX;
    if (lastInput & UP_MASK) yAxis = -GAMEPAD_MAX;
    if (lastInput & DOWN_MASK) yAxis = GAMEPAD_MAX;

    if (lastInput & FIRE_MASK) buttons |= 0x01;
    if (lastInput & SPECIAL1_MASK) buttons |= 0x02;
    if (lastInput & SPECIAL2_MASK) buttons |= 0x04;

    if (gamepadStateChanged(xAxis, yAxis, buttons, lastXAxis, lastYAxis, lastButtons)) {
        Gamepad.xAxis(xAxis);
        Gamepad.yAxis(yAxis);
        Gamepad.buttons(buttons);
        Gamepad.write();
        lastXAxis = xAxis;
        lastYAxis = yAxis;
        lastButtons = buttons;
    }
}

float mouseSpeedMultiplier() {
    return static_cast<float>(mouseSpeedLevel) / MOUSE_SPEED_LEVEL_DEFAULT;
}

float currentMouseSpeed() {
    const unsigned long heldMillis = millis() - mouseMoveStartTime;
    const float acceleratedSpeed = MOUSE_MIN_SPEED + static_cast<float>(heldMillis / MOUSE_ACCELERATION_STEP_MILLIS);
    return min(acceleratedSpeed, MOUSE_MAX_SPEED) * mouseSpeedMultiplier();
}

float mouseAxisDirection(const uint16_t negativeMask, const uint16_t positiveMask) {
    float direction = 0.0f;
    if (lastInput & negativeMask) direction = -1.0f;
    if (lastInput & positiveMask) direction = 1.0f;
    return direction;
}

int8_t takeWholePixels(float &remainder, const float delta) {
    remainder += delta;
    const float wholePixels = constrain(truncf(remainder), -127.0f, 127.0f);
    remainder -= wholePixels;
    return static_cast<int8_t>(wholePixels);
}

void moveMouse() {
    if (!(lastInput & DIRECTION_MASK)) {
        return;
    }
    if (millis() - lastMouseMoveTime < MOUSE_MOVE_INTERVAL_MILLIS) {
        return;
    }
    const float speed = currentMouseSpeed();
    const int8_t deltaX = takeWholePixels(mouseRemainderX, mouseAxisDirection(LEFT_MASK, RIGHT_MASK) * speed);
    const int8_t deltaY = takeWholePixels(mouseRemainderY, mouseAxisDirection(UP_MASK, DOWN_MASK) * speed);
    if (deltaX != 0 || deltaY != 0) {
        BootMouse.move(deltaX, deltaY);
    }
    lastMouseMoveTime = millis();
}

void setMouseButtonState(const uint16_t mask, const uint8_t button) {
    const bool pressed = lastInput & mask;
    if (pressed && !BootMouse.isPressed(button)) {
        BootMouse.press(button);
    } else if (!pressed && BootMouse.isPressed(button)) {
        BootMouse.release(button);
    }
}

void sendMouseOutput() {
    setMouseButtonState(FIRE_MASK, MOUSE_LEFT);
    setMouseButtonState(SPECIAL1_MASK, MOUSE_RIGHT);
    setMouseButtonState(SPECIAL2_MASK, MOUSE_MIDDLE);
    moveMouse();
}

void sendOutput() {
    switch (currentMode) {
        case KEYBOARD:
        case BOOT_KEYBOARD:
            sendKeyboardOutput();
            break;
        case GAMEPAD:
            sendGamepadOutput();
            break;
        case MOUSE:
            sendMouseOutput();
            break;
        default:
            break;
    }
}

bool readPca9555InputLevels(uint16_t &levels) {
    Wire.beginTransmission(PCA9555_ADDRESS);
    Wire.write(PCA9555_INPUT_REGISTER);
    if (Wire.endTransmission(false) != 0) {
        return false;
    }
    if (Wire.requestFrom(PCA9555_ADDRESS, PCA9555_INPUT_BYTES) != PCA9555_INPUT_BYTES) {
        return false;
    }
    const uint8_t lowPort = Wire.read();
    const uint8_t highPort = Wire.read();
    levels = static_cast<uint16_t>(lowPort | (highPort << 8));
    return true;
}

uint16_t readHardwareInput() {
    uint16_t levels = 0;
    if (!pca9555Initialized || !readPca9555InputLevels(levels)) {
        return 0;
    }
    return ~levels & INPUT_PIN_MASK;
}

void updateFireButtonStatistics() {
    const bool fireButtonPressed = currentInput & FIRE_MASK;
    if (fireButtonPressed && !fireButtonWasPressed) {
        fireButtonPressStartTime = millis();
        fireButtonActivationCount++;
    } else if (!fireButtonPressed && fireButtonWasPressed) {
        fireButtonTotalMillis += millis() - fireButtonPressStartTime;
    }
    fireButtonWasPressed = fireButtonPressed;
}

void updateDirectionStatistics() {
    const bool directionPressed = currentInput & DIRECTION_MASK;
    const bool directionWasPressedBefore = lastInput & DIRECTION_MASK;
    if (directionPressed && !directionWasPressedBefore) {
        directionActivationCount++;
    }
}

bool isMouseAccelerationGraceExpired() {
    return millis() - lastDirectionHeldTime > MOUSE_ACCELERATION_GRACE_MILLIS;
}

void resetMouseAcceleration() {
    mouseMoveStartTime = millis();
    lastMouseMoveTime = 0;
    mouseRemainderX = 0.0f;
    mouseRemainderY = 0.0f;
}

void updateMouseAcceleration() {
    const bool directionHeldNow = currentInput & DIRECTION_MASK;
    const bool directionHeldBefore = lastInput & DIRECTION_MASK;
    if (directionHeldNow && !directionHeldBefore && isMouseAccelerationGraceExpired()) {
        resetMouseAcceleration();
    }
    if (directionHeldNow || directionHeldBefore) {
        lastDirectionHeldTime = millis();
    }
}

void processInput(const uint16_t hardwareInput) {
    currentInput = hardwareInput;
    lastInputActivityTime = millis();

    handleModeSwitch();
    handleMouseSpeedButtons();
    handleDrawButtons();
    handleSwitch3();
    handleUpDoubleTap();
    handleDownDoubleTap();

    updateFireButtonStatistics();
    updateDirectionStatistics();
    updateMouseAcceleration();

    lastHardwareInput = hardwareInput;
    lastInput = currentInput;
    sendOutput();

    updateDisplayPowerState();
    if (displayInitialized) {
        updateDisplay();
    }
}

void handleUnchangedInput(const uint16_t hardwareInput) {
    if (switch3WasPressed) {
        currentInput = hardwareInput;
        handleSwitch3();
    }
    if (currentMode == MOUSE) {
        if (lastInput & DIRECTION_MASK) {
            lastDirectionHeldTime = millis();
        }
        moveMouse();
    }
    updateDisplayPowerState();
    if (fireButtonWasPressed && displayInitialized && !displayOff) {
        updateDisplay();
    }
}

void readPins() {
    const uint16_t hardwareInput = readHardwareInput();

    if (hardwareInput != lastHardwareInput) {
        processInput(hardwareInput);
    } else {
        handleUnchangedInput(hardwareInput);
    }
}

void showSplash() {
    display.clearDisplay();
    display.drawBitmap((SCREEN_WIDTH - LOGO_WIDTH) / 2,
                       (SCREEN_HEIGHT - LOGO_HEIGHT) / 2,
                       LOGO,
                       LOGO_WIDTH,
                       LOGO_HEIGHT,
                       SSD1306_WHITE);
    display.display();
}

void initializePCA9555() {
    if (pca9555Initialized) {
        return;
    }

    delay(50);
    ioport.begin();
    ioport.setClock(400000);
    for (uint8_t pin = 1; pin <= MAX_PIN; ++pin) {
        if (pin == GND_PIN) {
            ioport.pinMode(pin, OUTPUT);
            ioport.digitalWrite(pin, LOW);
        } else {
            ioport.pinMode(pin, INPUT);
            ioport.digitalWrite(pin, HIGH);
        }
    }
    pca9555Initialized = true;
}

bool initializeDisplay() {
    if (displayInitialized) {
        return true;
    }

    delay(100);
    delay(50);
    display = Adafruit_SSD1306(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
    delay(50);
    displayInitialized = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    return displayInitialized;
}

void reenumerateUsb() {
    USBDevice.detach();
    delay(USB_REENUMERATION_DELAY_MILLIS);
    USBDevice.attach();
}

void setup() {
    reenumerateUsb();
    SerialUSB.begin(SERIAL_BAUD_RATE);
    loadSettings();
    if (currentMode == BOOT_KEYBOARD) {
        BootKeyboard.begin();
        BootKeyboard.releaseAll();
    } else {
        Keyboard.begin();
        Keyboard.releaseAll();
        Gamepad.begin();
        Gamepad.releaseAll();
        BootMouse.begin();
        BootMouse.releaseAll();
        AbsoluteMouse.begin();
        AbsoluteMouse.releaseAll();
    }

    Wire.begin();

    if (initializeDisplay()) {
        showSplash();
    }
    initializePCA9555();
    loopStartTime = millis();
    lastInputActivityTime = millis();
}

void respondToOverflowedLine() {
    serialLineOverflowed = false;
    serialLineLength = 0;
    SerialUSB.println("err bad command");
}

bool readSerialLine() {
    while (SerialUSB.available()) {
        const char received = static_cast<char>(SerialUSB.read());
        if (received == '\n') {
            if (serialLineOverflowed) {
                respondToOverflowedLine();
                continue;
            }
            serialLine[serialLineLength] = '\0';
            serialLineLength = 0;
            return true;
        }
        if (received == '\r') {
            continue;
        }
        if (serialLineLength == SERIAL_LINE_MAX - 1) {
            serialLineOverflowed = true;
        } else if (!serialLineOverflowed) {
            serialLine[serialLineLength++] = received;
        }
    }
    return false;
}

const char *getModeId() {
    switch (currentMode) {
        case KEYBOARD: return "keyboard";
        case GAMEPAD: return "gamepad";
        case BOOT_KEYBOARD: return "bootkb";
        case MOUSE: return "mouse";
        case DRAW: return "draw";
        default: return "unknown";
    }
}

const char *getDrawStateId() {
    switch (drawSession.state()) {
        case DrawState::READY: return "ready";
        case DrawState::STARTED: return "started";
        case DrawState::DRAWING: return "drawing";
        case DrawState::ABORTED: return "aborted";
        default: return "idle";
    }
}

void reportStatus() {
    SerialUSB.print(getModeId());
    SerialUSB.print(" ");
    SerialUSB.println(getDrawStateId());
}

void wakeDisplay() {
    const bool displayWasOff = displayOff;
    lastInputActivityTime = millis();
    updateDisplayPowerState();
    if (displayWasOff) {
        updateDisplay();
    }
}

void handleSerial() {
    if (drawSession.isBusy() || !readSerialLine()) {
        return;
    }
    if (isQuery(serialLine, "ID")) {
        SerialUSB.println(DEVICE_ID);
        return;
    }
    if (isQuery(serialLine, "STATUS")) {
        reportStatus();
        return;
    }
    wakeDisplay();
    if (currentMode == DRAW) {
        drawSession.submitLine(serialLine, millis());
    } else {
        SerialUSB.println("err not in draw mode");
    }
}

void tickDrawSession() {
    if (currentMode != DRAW || millis() - lastDrawTickTime < DRAW_TICK_INTERVAL_MILLIS) {
        return;
    }
    lastDrawTickTime = millis();
    drawSession.tick(lastDrawTickTime);
}

void refreshDisplayOnDrawStateChange() {
    const DrawState drawState = drawSession.state();
    if (currentMode == DRAW && drawState != lastShownDrawState) {
        lastShownDrawState = drawState;
        updateDisplay();
    }
}

void loop() {
    handleSerial();
    tickDrawSession();
    if (!displayUpdatedAtLeastOnce && millis() - loopStartTime >= 2000) {
        updateDisplay();
        displayUpdatedAtLeastOnce = true;
    }
    readPins();
    savePendingSettings();
    refreshDisplayOnDrawStateChange();
}
