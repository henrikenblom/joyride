#include <Arduino.h>
#include "HID-Project.h"
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#define SCREEN_WIDTH 128
#define SCREEN_HEIGHT 32
#define OLED_RESET    (-1)

Adafruit_SSD1306 display;
bool displayInitialized = false;

enum Mode {
    MODE_KEYBOARD = 0,
    MODE_GAMEPAD = 1,
    MODE_COUNT = 2
};

Mode currentMode = MODE_KEYBOARD;
bool switch1WasPressed = false;

uint16_t JOY_DOWN = 0b0000000000000010;
uint16_t JOY_LEFT = 0b0000000000100000;
uint16_t JOY_FIRE = 0b0000000000000100;
uint16_t JOY_UP = 0b0000000010000000;
uint16_t JOY_RIGHT = 0b0000000001000000;
uint16_t SWITCH1 = 0b0000000000010000;
uint16_t JOY_SPECIAL1 = 0b0000001000000000;
uint16_t JOY_SPECIAL2 = 0b0000010000000000;

constexpr int debounceSamples = 400;
constexpr unsigned long doubleTapWindowMillis = 300;

uint16_t currentInput = 0;
uint16_t lastInput = 0;
uint16_t lastHardwareInput = 0;
uint16_t pinCounts[9] = {};

unsigned long lastUpPressTime = 0;
unsigned long lastDownPressTime = 0;
bool lastUpState = false;
bool lastDownState = false;

void updateDisplay() {
    if (displayInitialized) {
        display.clearDisplay();
        display.setCursor(0, 0);

        display.print("Mode: ");
        display.println(currentMode == MODE_KEYBOARD ? "Keyboard" : "Gamepad");

        display.print("Inputs: ");
        for (int i = 10; i >= 0; --i) {
            display.print(lastInput >> i & 1);
        }
        display.display();
    }
}

bool isWithinDoubleTapWindow(const unsigned long lastPressTime) {
    return millis() - lastPressTime < doubleTapWindowMillis;
}

bool isPressed(uint16_t input, uint16_t mask) {
    return input & mask;
}

bool hasOtherInputsActive(uint16_t input, uint16_t excludeMask) {
    const uint16_t otherInputs = input & ~excludeMask;
    return otherInputs != 0;
}

void handleUpDoubleTap() {
    const bool currentUpState = isPressed(currentInput, JOY_UP);

    if (currentUpState && !lastUpState) {
        if (!hasOtherInputsActive(currentInput, JOY_UP) && isWithinDoubleTapWindow(lastUpPressTime)) {
            currentInput |= JOY_SPECIAL1;
            lastUpPressTime = 0;
        } else {
            lastUpPressTime = millis();
        }
    }

    lastUpState = currentUpState;
}

void handleDownDoubleTap() {
    const bool currentDownState = isPressed(currentInput, JOY_DOWN);

    if (currentDownState && !lastDownState) {
        if (!hasOtherInputsActive(currentInput, JOY_DOWN) && isWithinDoubleTapWindow(lastDownPressTime)) {
            currentInput |= JOY_SPECIAL2;
            lastDownPressTime = 0;
        } else {
            lastDownPressTime = millis();
        }
    }

    lastDownState = currentDownState;
}

void handleModeSwitch() {
    const bool switch1Pressed = isPressed(currentInput, SWITCH1);

    if (switch1Pressed && !switch1WasPressed) {
        currentMode = (currentMode == MODE_KEYBOARD) ? MODE_GAMEPAD : MODE_KEYBOARD;
        if (displayInitialized) {
            updateDisplay();
        }
    }
    switch1WasPressed = switch1Pressed;
}

void sendKeyboardOutput() {
    if (lastInput & JOY_UP) {
        Keyboard.add(KEY_UP_ARROW);
    } else {
        Keyboard.remove(KEY_UP_ARROW);
    }
    if (lastInput & JOY_DOWN) {
        Keyboard.add(KEY_DOWN_ARROW);
    } else {
        Keyboard.remove(KEY_DOWN_ARROW);
    }
    if (lastInput & JOY_LEFT) {
        Keyboard.add(KEY_LEFT_ARROW);
    } else {
        Keyboard.remove(KEY_LEFT_ARROW);
    }
    if (lastInput & JOY_RIGHT) {
        Keyboard.add(KEY_RIGHT_ARROW);
    } else {
        Keyboard.remove(KEY_RIGHT_ARROW);
    }
    if (lastInput & JOY_FIRE) {
        Keyboard.add(' ');
    } else {
        Keyboard.remove(' ');
    }
    if (lastInput & JOY_SPECIAL1) {
        Keyboard.add('e');
    } else {
        Keyboard.remove('e');
    }
    if (lastInput & JOY_SPECIAL2) {
        Keyboard.add('q');
    } else {
        Keyboard.remove('q');
    }
    Keyboard.send();
}

void sendGamepadOutput() {
    static int16_t lastXAxis = 0;
    static int16_t lastYAxis = 0;
    static uint8_t lastButtons = 0;

    int16_t xAxis = 0;
    int16_t yAxis = 0;
    uint8_t buttons = 0;

    if (lastInput & JOY_LEFT) xAxis = -32767;
    if (lastInput & JOY_RIGHT) xAxis = 32767;
    if (lastInput & JOY_UP) yAxis = -32767;
    if (lastInput & JOY_DOWN) yAxis = 32767;

    if (lastInput & JOY_FIRE) buttons |= 0x01;
    if (lastInput & JOY_SPECIAL1) buttons |= 0x02;
    if (lastInput & JOY_SPECIAL2) buttons |= 0x04;

    if (xAxis != lastXAxis || yAxis != lastYAxis || buttons != lastButtons) {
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
    if (currentMode == MODE_KEYBOARD) {
        sendKeyboardOutput();
    } else {
        sendGamepadOutput();
    }
}

uint16_t readHardwareInput() {
    memset(pinCounts, 0, sizeof(pinCounts));
    for (int sample = 0; sample < debounceSamples; ++sample) {
        for (uint8_t pin = 1; pin <= 8; pin++) {
            if (digitalRead(pin) == LOW) {
                pinCounts[pin]++;
            }
        }
        if (!(PORT->Group[PORTA].IN.reg & PORT_PA03)) {
            pinCounts[0]++;
        }
    }

    uint16_t hardwareInput = 0;
    for (uint8_t pin = 0; pin <= 8; pin++) {
        if (pinCounts[pin] > debounceSamples / 2) {
            hardwareInput |= 1 << pin;
        }
    }
    return hardwareInput;
}

void readPins() {
    const uint16_t hardwareInput = readHardwareInput();

    if (hardwareInput != lastHardwareInput) {
        currentInput = hardwareInput;

        handleModeSwitch();
        handleUpDoubleTap();
        handleDownDoubleTap();

        lastHardwareInput = hardwareInput;
        lastInput = currentInput;
        sendOutput();

        if (displayInitialized) {
            updateDisplay();
        }
    }
}

bool initializeDisplay() {
    if (!displayInitialized) {
        delay(100);
        Wire.begin();
        delay(50);
        display = Adafruit_SSD1306(SCREEN_WIDTH, SCREEN_HEIGHT, &Wire, OLED_RESET);
        delay(50);
        displayInitialized = display.begin(SSD1306_SWITCHCAPVCC, 0x3C);
    }
    return displayInitialized;
}

void setup() {
    Keyboard.begin();
    Gamepad.begin();

    PORT->Group[PORTA].DIRCLR.reg = PORT_PA03;
    PORT->Group[PORTA].PINCFG[3].bit.INEN = 1;
    PORT->Group[PORTA].PINCFG[3].bit.PULLEN = 1;
    PORT->Group[PORTA].OUTSET.reg = PORT_PA03;
    for (int pin = PIN_PA00; pin <= PIN_PA07; ++pin) {
        pinMode(pin, INPUT_PULLUP);
    }

    if (initializeDisplay()) {
        display.clearDisplay();
        display.setTextSize(1);
        display.setTextColor(SSD1306_WHITE);
        display.setCursor(0, 0);
        display.println("Join the joyride.");
        display.display();
    }
}

void loop() {
    readPins();
}
