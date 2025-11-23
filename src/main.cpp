#include <Arduino.h>
#include "HID-Project.h"
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <FlashStorage.h>
#include "logo.h"

constexpr int SCREEN_WIDTH = 128;
constexpr int SCREEN_HEIGHT = 32;
constexpr int OLED_RESET = -1;
constexpr int DEBOUNCE_SAMPLES = 400;
constexpr unsigned long DOUBLE_TAP_WINDOW_MILLIS = 300;
constexpr unsigned long LONG_PRESS_DURATION_MILLIS = 2000;
constexpr unsigned long DISPLAY_DIM_TIMEOUT_MILLIS = 60000;
constexpr unsigned long DISPLAY_OFF_TIMEOUT_MILLIS = 120000;
constexpr int16_t GAMEPAD_MAX = 32767;
constexpr uint16_t DOWN_MASK = 0b0000000000000010;
constexpr uint16_t FIRE_MASK = 0b0000000000000100;
constexpr uint16_t SWITCH3_MASK = 0b0000000000001000;
constexpr uint16_t MODE_SWITCH_MASK = 0b0000000000010000;
constexpr uint16_t LEFT_MASK = 0b0000000000100000;
constexpr uint16_t RIGHT_MASK = 0b0000000001000000;
constexpr uint16_t UP_MASK = 0b0000000010000000;
constexpr uint16_t SPECIAL1_MASK = 0b0000001000000000;
constexpr uint16_t SPECIAL2_MASK = 0b0000010000000000;
constexpr uint16_t DIRECTION_MASK = UP_MASK | DOWN_MASK | LEFT_MASK | RIGHT_MASK;

enum Mode {
    KEYBOARD = 0,
    GAMEPAD = 1,
    MODE_COUNT = 2
};

struct Settings {
    bool valid;
    Mode mode;
};

FlashStorage(settingsStorage, Settings);

struct Point {
    int16_t x;
    int16_t y;
};

Adafruit_SSD1306 display;
bool displayInitialized = false;
unsigned long loopStartTime;
bool displayUpdatedAtLeastOnce = false;
uint16_t currentInput = 0;
uint16_t lastInput = 0;
uint16_t lastHardwareInput = 0;
uint16_t pinSampleCount[9] = {};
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

const char *getModeText() {
    return currentMode == KEYBOARD ? "Keyboard" : "Gamepad";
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

void updateDisplay() {
    if (!displayInitialized || displayOff) {
        return;
    }

    constexpr int16_t controlCenterX = 110;
    constexpr int16_t controlCenterY = 16;
    constexpr int16_t arrowSize = 6;
    constexpr int16_t arrowSpacing = 8;
    constexpr int16_t fireButtonRadius = 3;

    display.clearDisplay();
    display.setCursor(0, 0);
    display.print("Mode: ");
    display.println(getModeText());

    drawUpArrow(controlCenterX, controlCenterY, arrowSize, arrowSpacing, lastInput & UP_MASK);
    drawDownArrow(controlCenterX, controlCenterY, arrowSize, arrowSpacing, lastInput & DOWN_MASK);
    drawLeftArrow(controlCenterX, controlCenterY, arrowSize, arrowSpacing, lastInput & LEFT_MASK);
    drawRightArrow(controlCenterX, controlCenterY, arrowSize, arrowSpacing, lastInput & RIGHT_MASK);
    drawFireButton(controlCenterX, controlCenterY, fireButtonRadius, lastInput & FIRE_MASK);

    displayStatistics();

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

void saveMode() {
    Settings settings;
    settings.valid = true;
    settings.mode = currentMode;
    settingsStorage.write(settings);
}

Mode loadMode() {
    Settings settings = settingsStorage.read();
    if (settings.valid) {
        return settings.mode;
    }
    return KEYBOARD;
}

void toggleMode() {
    currentMode = currentMode == KEYBOARD ? GAMEPAD : KEYBOARD;
    saveMode();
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
    if (lastInput & mask) {
        Keyboard.add(key);
    } else {
        Keyboard.remove(key);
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
    Keyboard.send();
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

void sendOutput() {
    if (currentMode == KEYBOARD) {
        sendKeyboardOutput();
    } else {
        sendGamepadOutput();
    }
}

void samplePins() {
    for (int sample = 0; sample < DEBOUNCE_SAMPLES; ++sample) {
        for (uint8_t pin = 1; pin <= 8; pin++) {
            if (digitalRead(pin) == LOW) {
                pinSampleCount[pin]++;
            }
        }
        if (!(PORT->Group[PORTA].IN.reg & PORT_PA03)) {
            pinSampleCount[3]++;
        }
    }
}

bool isPinActive(const uint8_t pin) {
    return pinSampleCount[pin] > DEBOUNCE_SAMPLES / 2;
}

uint16_t buildInputState() {
    uint16_t inputState = 0;
    for (uint8_t pin = 1; pin <= 8; pin++) {
        if (pin == 3) {
            if (isPinActive(3)) {
                inputState |= 1 << 3;
            }
        } else if (isPinActive(pin)) {
            inputState |= 1 << pin;
        }
    }
    return inputState;
}

uint16_t readHardwareInput() {
    memset(pinSampleCount, 0, sizeof(pinSampleCount));
    samplePins();
    return buildInputState();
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

void processInput(const uint16_t hardwareInput) {
    currentInput = hardwareInput;
    lastInputActivityTime = millis();

    handleModeSwitch();
    handleSwitch3();
    handleUpDoubleTap();
    handleDownDoubleTap();

    updateFireButtonStatistics();
    updateDirectionStatistics();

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

void configurePin3() {
    PORT->Group[PORTA].DIRCLR.reg = PORT_PA03;
    PORT->Group[PORTA].PINCFG[3].bit.INEN = 1;
    PORT->Group[PORTA].PINCFG[3].bit.PULLEN = 1;
    PORT->Group[PORTA].OUTSET.reg = PORT_PA03;
}

void configurePins() {
    configurePin3();
    for (int pin = PIN_PA00; pin <= PIN_PA07; ++pin) {
        pinMode(pin, INPUT_PULLUP);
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

bool initializeDisplay() {
    if (displayInitialized) {
        return true;
    }

    delay(100);
    Wire.begin();
    delay(50);
    display = Adafruit_SSD1306(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
    delay(50);
    displayInitialized = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
    display.setTextSize(1);
    display.setTextColor(SSD1306_WHITE);
    return displayInitialized;
}

void setup() {
    Keyboard.begin();
    Gamepad.begin();
    configurePins();

    currentMode = loadMode();

    if (initializeDisplay()) {
        showSplash();
    }
    loopStartTime = millis();
    lastInputActivityTime = millis();
}

void loop() {
    if (!displayUpdatedAtLeastOnce && millis() - loopStartTime >= 2000) {
        updateDisplay();
        displayUpdatedAtLeastOnce = true;
    }
    readPins();
}
